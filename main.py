from service.run import run_pipeline
import argparse


def main():
    parser = argparse.ArgumentParser(
        description="Chapterize: Convert YouTube videos to shorts"
    )
    parser.add_argument("--video", required=True, help="YouTube URL or local video file")
    parser.add_argument(
        "--lang", default="tr", help="Language spoken in the video (default: tr)"
    )
    parser.add_argument(
        "--speakers", type=int, help="Maximum number of speakers (default: estimated)"
    )
    parser.add_argument(
        "--light",
        action="store_true",
        help="Render 720x1280 with less CPU, for small servers",
    )
    args = parser.parse_args()

    run_pipeline(
        source=args.video,
        language=args.lang,
        max_speakers=args.speakers,
        light=args.light,
    )


if __name__ == "__main__":
    main()
