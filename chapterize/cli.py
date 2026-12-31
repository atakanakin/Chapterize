import argparse
import dataclasses
import logging
import sys
from pathlib import Path

from chapterize.lock import AlreadyRunning, single_run
from chapterize.settings import Settings, SettingsError
from chapterize.store import Store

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

    commands.add_parser("nightly", help="process the queue, meant for cron")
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


def _nightly(args: argparse.Namespace, settings: Settings) -> None:
    from chapterize.nightly import Nightly
    from chapterize.pipeline import Pipeline

    with single_run(settings.home / "lock"):
        nightly = Nightly(
            Store(settings.home / DATABASE),
            Pipeline.from_settings(settings),
            settings.home / "shorts",
            settings.youtube_cookies,
        )
        print("\n".join(nightly.process_queue()) or "Nothing to do")


COMMANDS = {"make": _make, "add": _add, "nightly": _nightly}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    args = _parser().parse_args()
    try:
        COMMANDS[args.command](args, Settings.load())
    except (SettingsError, AlreadyRunning, ValueError) as error:
        sys.exit(f"Error: {error}")
