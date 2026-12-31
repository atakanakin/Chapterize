import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from chapterize.pipeline import Pipeline
from chapterize.publishing.publisher import Publisher
from chapterize.sources.telegram import TelegramBot, TelegramInbox
from chapterize.sources.youtube import YouTubeVideo
from chapterize.store import MAX_ATTEMPTS, Store

log = logging.getLogger(__name__)


class Nightly:
    """
    The unattended run. Its methods return lines for the report to the user.

    Without a publisher, the finished shorts are kept until there is one.
    """

    def __init__(
        self,
        store: Store,
        pipeline: Pipeline,
        shorts_dir: Path,
        publisher: Optional[Publisher] = None,
        cookies: Optional[Path] = None,
        inbox: Optional[TelegramInbox] = None,
        bot: Optional[TelegramBot] = None,
    ):
        self._store = store
        self._pipeline = pipeline
        self._shorts_dir = shorts_dir
        self._publisher = publisher
        self._cookies = cookies
        self._inbox = inbox
        self._bot = bot

    def run(self) -> List[str]:
        report = []
        if self._inbox:
            try:
                self._inbox.collect()
            except Exception as error:
                log.exception("Reading Telegram failed")
                report.append(f"❌ Telegram: {error}")
        report += self.process_queue()
        if self._publisher:
            try:
                report += self._publisher.publish(datetime.now(timezone.utc))
            except Exception as error:
                log.exception("Publishing failed")
                report.append(f"❌ Buffer: {error}")
        if self._bot and report:
            try:
                self._bot.send("\n".join(report))
            except Exception:
                log.exception("Could not send the report")
        return report

    def process_queue(self) -> List[str]:
        """Makes shorts from every queued video. One failure does not stop the rest."""
        report = []
        for queued in self._store.pending_videos():
            video = YouTubeVideo(queued.id, self._cookies)
            self._store.start_attempt(video.id)
            output_dir = self._shorts_dir / video.id
            shutil.rmtree(output_dir, ignore_errors=True)
            try:
                shorts = self._pipeline.run(video, output_dir)
            except Exception as error:
                log.exception("%s failed", video.url)
                self._store.record_failure(video.id, str(error))
                gave_up = queued.attempts + 1 >= MAX_ATTEMPTS
                plan = "vazgeçtim, linki yeniden atarsan tekrar denerim"
                plan = plan if gave_up else "sonraki gece tekrar deneyeceğim"
                report.append(f"❌ {video.url}: {error} ({plan})")
                continue
            self._store.finish_video(video.id, shorts)
            report.append(f"🎬 {video.url}: {len(shorts)} klip")
        return report
