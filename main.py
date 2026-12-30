from service.run import run_pipeline
import argparse


def main():
    parser = argparse.ArgumentParser(
        description="Chapterize: Convert YouTube videos to shorts"
    )
    parser.add_argument("--video", required=True, help="YouTube video URL to process")
    parser.add_argument(
        "--lang", default="tr", help="Language spoken in the video (default: tr)"
    )
    parser.add_argument(
        "--speakers", type=int, help="Number of speakers (default: estimated)"
    )
    args = parser.parse_args()

    run_pipeline(
        youtube_url=args.video, language=args.lang, num_speakers=args.speakers
    )


if __name__ == "__main__":
    main()
