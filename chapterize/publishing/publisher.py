import logging
from collections import Counter
from datetime import datetime
from typing import List, Optional, Tuple

from chapterize.publishing.buffer import (
    BufferClient,
    BufferError,
    Channel,
    Organization,
    Post,
    PostRefused,
)
from chapterize.publishing.schedule import MARGIN, Scheduler
from chapterize.store import Store, WaitingClip

log = logging.getLogger(__name__)


class Publisher:
    """Schedules the waiting clips on every channel that is connected to Buffer."""

    def __init__(
        self, buffer: BufferClient, store: Store, scheduler: Scheduler, category_id: str
    ):
        self._buffer = buffer
        self._store = store
        self._scheduler = scheduler
        self._category_id = category_id

    def publish(self, now: datetime) -> List[str]:
        """
        Schedules as many clips as Buffer accepts and returns lines for the report.

        The rest waits for the next run, and so do clips after an unexpected error.
        """
        clips = self._store.waiting_clips()
        if not clips:
            return []
        organization, channels, report = self._channels()
        if not channels:
            report.append(f"⚠️ Buffer'da kullanılabilir kanal yok, {len(clips)} klip bekliyor")
            return report

        since = min([now, *(clip.due_at for clip in clips if clip.due_at)])
        posts = self._buffer.posts(organization, channels, since)
        scheduled = Counter(p.channel_id for p in posts if p.is_scheduled)
        for clip in clips:
            missing = self._missing_channels(clip, channels, posts)
            is_late = clip.due_at is not None and clip.due_at < now + MARGIN
            if not missing or (is_late and len(missing) < len(channels)):
                self._finish(clip)
                continue
            if any(scheduled[c.id] >= organization.scheduled_limit for c in missing):
                report.append("Buffer dolu, yer açılınca devam edeceğim")
                break
            if not clip.path.is_file():
                report.append(f"❌ {clip.title}: dosyası silinmiş")
                self._finish(clip)
                continue

            due = clip.due_at
            if due is None or is_late:
                due = self._scheduler.next_slot(now, self._last_due(posts))
                self._store.set_due(clip.id, due)
            lines, created, failed = self._schedule(organization, clip, missing, due)
            report += lines
            posts += created
            scheduled.update(post.channel_id for post in created)
            if failed:
                break
            self._finish(clip)

        if waiting := len(self._store.waiting_clips()):
            report.append(f"⏳ {waiting} klip sırada bekliyor")
        return report

    def send_draft(self, now: datetime) -> List[str]:
        """Sends the first waiting clip as a draft, to try the connection safely."""
        clips = self._store.waiting_clips()
        if not clips:
            return ["No clip is waiting"]
        organization, channels, report = self._channels()
        due = self._scheduler.next_slot(now, None)
        video_id = self._buffer.upload(organization, clips[0].path)
        for channel in channels:
            self._buffer.create_post(
                channel, video_id, clips[0].title, due, self._category_id, draft=True
            )
            report.append(f"Draft of '{clips[0].title}' on {channel.service} {channel.name}")
        return report

    def _channels(self) -> Tuple[Organization, List[Channel], List[str]]:
        """The usable channels, and a report line for each of the others."""
        organization = self._buffer.organization()
        channels = self._buffer.channels(organization)
        report = [
            f"⚠️ {c.service} {c.name} atlandı: {c.problem}" for c in channels if c.problem
        ]
        return organization, [c for c in channels if not c.problem], report

    def _missing_channels(
        self, clip: WaitingClip, channels: List[Channel], posts: List[Post]
    ) -> List[Channel]:
        """The channels without the clip. Finds posts whose answer was lost, too."""
        if clip.due_at:
            for post in posts:
                if post.due_at == clip.due_at:
                    self._store.add_post(clip.id, post.channel_id, post.id)
        handled = self._store.handled_channels(clip.id)
        return [c for c in channels if c.id not in handled]

    def _last_due(self, posts: List[Post]) -> Optional[datetime]:
        times = [post.due_at for post in posts]
        if own := self._store.last_due():
            times.append(own)
        return max(times, default=None)

    def _schedule(
        self,
        organization: Organization,
        clip: WaitingClip,
        channels: List[Channel],
        due: datetime,
    ) -> Tuple[List[str], List[Post], bool]:
        """Returns report lines, the created posts, and whether to try again later."""
        log.info("Uploading '%s'", clip.title)
        try:
            video_id = self._buffer.upload(organization, clip.path)
        except PostRefused as error:
            return [f"❌ {clip.title}: {error}"], [], False
        except BufferError as error:
            return [f"❌ {clip.title}: {error}"], [], True

        problems, created, failed = [], [], False
        for channel in channels:
            try:
                post_id = self._buffer.create_post(
                    channel, video_id, clip.title, due, self._category_id
                )
            except BufferError as error:
                problems.append(f"❌ {clip.title} ({channel.service}): {error}")
                if isinstance(error, PostRefused):
                    self._store.add_post(clip.id, channel.id, error=str(error))
                else:
                    failed = True
                continue
            self._store.add_post(clip.id, channel.id, post_id)
            created.append(Post(channel.id, due, True, post_id))

        if not created:
            return problems, [], failed
        ids = {post.channel_id for post in created}
        services = ", ".join(c.service for c in channels if c.id in ids)
        line = f"📅 {self._scheduler.local(due):%d.%m %H:%M} {clip.title} ({services})"
        return [line, *problems], created, failed

    def _finish(self, clip: WaitingClip) -> None:
        self._store.finish_clip(clip.id)
        clip.path.unlink(missing_ok=True)
        try:
            clip.path.parent.rmdir()
        except OSError:
            pass  # Other clips of the video are still there
