import argparse
import dataclasses
import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

from chapterize.http import HttpError
from chapterize.lock import AlreadyRunning, single_run
from chapterize.publishing.buffer import BufferClient, BufferError
from chapterize.publishing.publisher import Publisher
from chapterize.publishing.schedule import Scheduler
from chapterize.settings import Settings, SettingsError
from chapterize.sources.telegram import TelegramBot, TelegramInbox
from chapterize.store import Store
from chapterize.updater import update_yt_dlp

DATABASE = "chapterize.db"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chapterize", description="Turns YouTube videos into vertical shorts"
    )
    commands = parser.add_subparsers(dest="command", required=True)

    make = commands.add_parser("make", help="make shorts from one video")
    make.add_argument("source", help="YouTube link or local video file")
    make.add_argument("--lang", help="language spoken in the video, such as tr or en")
    make.add_argument("--speakers", type=int, help="maximum number of speakers")
    make.add_argument(
        "--light", action="store_true", help="spend less CPU, for small servers"
    )
    make.add_argument(
        "--out", type=Path, default=Path("shorts"), help="output folder (default: shorts)"
    )

    add = commands.add_parser("add", help="queue videos for the nightly run")
    add.add_argument("links", nargs="+", help="YouTube links")

    commands.add_parser("nightly", help="process the queue and publish, meant for cron")

    commands.add_parser("collect", help="queue the links sent to the Telegram bot")

    publish = commands.add_parser("publish", help="schedule finished shorts on Buffer")
    publish.add_argument(
        "--draft",
        action="store_true",
        help="only send the first short as a draft, to try the connection",
    )
    return parser


def _make(args: argparse.Namespace, settings: Settings) -> None:
    from chapterize.pipeline import Pipeline
    from chapterize.sources import open_source

    settings = dataclasses.replace(
        settings,
        language=args.lang or settings.language,
        light=args.light or settings.light,
    )
    pipeline = Pipeline.from_settings(settings)
    source = open_source(args.source, settings.youtube_cookies)
    for short in pipeline.run(source, args.out, args.speakers):
        short.path.with_suffix(".txt").write_text(short.title, encoding="utf-8")
        print(f"{short.path}  {short.title}")


def _add(args: argparse.Namespace, settings: Settings) -> None:
    from chapterize.sources.youtube import find_video_ids

    store = Store(settings.home / DATABASE)
    for link in args.links:
        ids = find_video_ids(link)
        if not ids:
            raise ValueError(f"Not a YouTube video link: {link}")
        for video_id in ids:
            added = store.add_video(video_id)
            print(f"{video_id}: {'queued' if added else 'already queued or done'}")


def _publisher(settings: Settings, store: Store) -> Publisher:
    return Publisher(
        BufferClient(settings.require("buffer_api_key")),
        store,
        Scheduler(settings.post_windows, settings.timezone),
        settings.youtube_category_id,
    )


def _publish(args: argparse.Namespace, settings: Settings) -> None:
    with single_run(settings.home / "lock"):
        publisher = _publisher(settings, Store(settings.home / DATABASE))
        now = datetime.now(timezone.utc)
        report = publisher.send_draft(now) if args.draft else publisher.publish(now)
        print("\n".join(report) or "Nothing to do")


def _telegram(settings: Settings) -> TelegramBot:
    token = settings.require("telegram_bot_token")
    return TelegramBot(token, settings.telegram_chat_id)


def _collect(args: argparse.Namespace, settings: Settings) -> None:
    with single_run(settings.home / "lock"):
        store = Store(settings.home / DATABASE)
        results = TelegramInbox(_telegram(settings), store).collect()
        print("\n".join(results) or "No new message")


def _nightly(args: argparse.Namespace, settings: Settings) -> None:
    from chapterize.nightly import Nightly
    from chapterize.pipeline import Pipeline

    # Cron can start collect in the same minute, which only takes some seconds.
    with single_run(settings.home / "lock", wait=120):
        update_yt_dlp()
        store = Store(settings.home / DATABASE)
        # Without a chat id, the bot cannot tell its owner from strangers.
        has_chat = settings.telegram_bot_token and settings.telegram_chat_id
        bot = _telegram(settings) if has_chat else None
        nightly = Nightly(
            store,
            Pipeline.from_settings(settings),
            settings.home / "shorts",
            _publisher(settings, store) if settings.buffer_api_key else None,
            settings.youtube_cookies,
            TelegramInbox(bot, store) if bot else None,
            bot,
        )
        print("\n".join(nightly.run()) or "Nothing to do")


COMMANDS = {
    "make": _make,
    "add": _add,
    "collect": _collect,
    "publish": _publish,
    "nightly": _nightly,
}


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    args = _parser().parse_args()
    try:
        COMMANDS[args.command](args, Settings.load())
    except (SettingsError, AlreadyRunning, BufferError, HttpError, ValueError) as error:
        sys.exit(f"Error: {error}")
