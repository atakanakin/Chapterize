import argparse
import dataclasses
import logging
import sys
from pathlib import Path

from chapterize.settings import Settings, SettingsError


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


COMMANDS = {"make": _make}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    args = _parser().parse_args()
    try:
        COMMANDS[args.command](args, Settings.load())
    except (SettingsError, ValueError) as error:
        sys.exit(f"Error: {error}")
