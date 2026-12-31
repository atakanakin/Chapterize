# Chapterize

An automated pipeline that converts YouTube videos into **short-form vertical (9:16) videos** with **smart framing** and **multi-speaker subtitles**.

The pipeline performs the following steps:

- **Download:** Fetches high-quality audio and video from YouTube.
- **Lightweight Transcription:**
  - Uses [TinyASR](https://github.com/dkaraush/tinyasr) for text and word timing.
  - Runs on the CPU, with about 40 MB of models and no PyTorch.
- **Speaker Diarization:** Gemini listens to each selected clip and tells who says each sentence.
- **Content Analysis:** Uses Gemini to pick the moments that work as **standalone clips** and filters them by engagement score.
- **Smart Video Processing:**
  - **Streamer Detection:** Automatically detects facecams/bounding boxes.
  - **Dynamic Layout:**
    - If a streamer is detected: Applies a **Split-Screen** layout (Streamer Top / Content Bottom).
    - If no streamer is detected: Applies a standard **Center Crop**.
- **Dynamic Subtitles:**
  - Burns ASS subtitles into the video.
  - Shows up to four words at a time, on at most two lines, with the spoken word slightly brighter.
  - Hides one letter of swear words ("f*ck"). There is no word list: Gemini marks them while it listens to the clip.
  - Applies **Contextual Coloring** to speakers based on talk-time rank (e.g., Main Speaker = White, Secondary = Gold).
- **Production:** Outputs final short videos ready for publishing.

---

## Requirements

- An Apple Silicon Mac or x86-64 Linux. On other platforms, build TinyASR first with `scripts/build_tinyasr.sh` (needs Rust).
- [`uv`](https://docs.astral.sh/uv/)
- **Google Gemini API key** (picks the clips, finds the facecam and the speakers; the free tier is enough)

Everything else, including ffmpeg and the JavaScript runtime that `yt-dlp` needs, comes with the dependencies. The speech models (40 MB) are downloaded to `~/.cache/chapterize` on the first run.

## Setup

```bash
uv sync
cp example.env .env   # then fill in GEMINI_API_KEY
```

## Settings

Set in `.env`. Only the key is required, `example.env` shows the defaults.

- `GEMINI_API_KEY`
- `GEMINI_MODEL`: Picks the clips from the transcript, one request per video.
- `GEMINI_VISION_MODEL`: Finds the facecam in three frames, one request per video, and listens to the clips, one request per clip.
- `ENGAGEMENT_THRESHOLD`: Clips that score lower are not rendered.
- `VIDEO_LANGUAGE`: Language spoken in the videos. Another language downloads its own 30-38 MB model.
- `LIGHT`: Set to `true` to spend less CPU on encoding, for small servers. Shorts are 1080x1920 either way.
- `YOUTUBE_COOKIES`: Path of a Netscape cookies file. Only needed where YouTube answers "Sign in to confirm you're not a bot", which is common on servers.

Both model settings take [model ids](https://aistudio.google.com/docs/models) in order of preference. The next one is used when a model is out of quota, overloaded or retired.

Google does not publish the free limits for these models. In December 2026, users reported about 20 requests a day for Helium and for Hydrogen, and 500 for Flash-Lite. Your own limits are in [AI Studio](https://aistudio.google.com/rate-limit). On the free tier, Google may use what you send to improve its products.

---

## Make shorts from one video

```bash
uv run chapterize make "https://www.youtube.com/watch?v=VIDEO_ID"
```

The source can also be a local video file. Shorts are written to `shorts/` as `{video}_{number}.mp4`, with the title in a `.txt` file next to it.

Options: `--out FOLDER`, `--lang en`, `--speakers 2` (maximum number of speakers), `--light`.

## Work through a queue

```bash
uv run chapterize add "https://www.youtube.com/watch?v=VIDEO_ID"
uv run chapterize nightly
```

`nightly` makes shorts from every queued video. A video that fails is tried again in the next runs, three times in total, and does not stop the others. Only one run works at a time.

## Publish through Buffer

With `BUFFER_API_KEY` set, `nightly` also schedules the shorts on every channel connected to [Buffer](https://buffer.com), on all of them at the same time.

```bash
uv run chapterize publish --draft   # try it: sends one short as a draft
uv run chapterize publish           # schedule the finished shorts now
```

- Create the key in Buffer under Settings > API. Keys made before December 3, 2026 cannot upload videos.
- `POST_WINDOWS` holds the hours in which posts go out, such as `12:00-15:00,18:00-22:00`, in `TIMEZONE`. Each range gets one post a day at a random minute, so there must be `POSTS_PER_DAY` ranges.
- New posts go after the latest one already scheduled in Buffer, also if you scheduled that one by hand.
- Buffer's free plan holds 10 scheduled posts per channel. The other shorts wait and are scheduled in later runs.
- Channels that are disconnected, locked or paused are skipped. Only channels that support automatic publishing work, so personal Instagram profiles do not.
- `YOUTUBE_CATEGORY_ID` is the category on YouTube, `24` (Entertainment) by default.

---

The queue and the finished shorts are kept in `~/.local/share/chapterize`, or in the folder set as `CHAPTERIZE_HOME`.

A 1 GB server without swap is enough. On an Oracle Cloud micro instance, rendering takes about 3 seconds per second of video. An M2 Mac renders about 6 times faster than real time.

---

## Subtitle Styling

The pipeline uses a **Contextual Ranking System** to assign colors. It calculates who speaks the most in a specific clip and assigns colors from a priority palette:

1. **Rank 1 (Main Speaker):** White (`&H20FFFFFF`)
2. **Rank 2 (Secondary):** Gold / Amber (`&H2032C9FF`)
3. **Rank 3 (Tertiary):** Pastel Red (`&H206060FF`)
4. **Rank 4 (Quaternary):** Sky Blue (`&H20FFC080`)
5. **Rank 5:** Light Green (`&H2080F080`)
6. **Rank 6:** Lavender (`&H20F090D0`)

_Font:_ Montserrat Black (900).

---

## Code

```
chapterize/
  cli.py        command line
  settings.py   everything read from .env
  pipeline.py   one video -> shorts
  nightly.py    the unattended run over the queue
  store.py      SQLite database with the queue and the finished shorts
  sources/      YouTube videos and local files
  speech/       speech to text with TinyASR
  ai/           Gemini: clip selection, speakers, facecam. Prompts are in ai/prompts/
  video/        subtitles and rendering
  publishing/   Buffer and the posting schedule
```

- Working files live in a temporary folder that is removed after every run.
- `speech/native/` holds the compiled TinyASR library (Apache-2.0, see `LICENSE-tinyasr`). Its commit is pinned in `scripts/build_tinyasr.sh` and must match the one in `speech/model_store.py`.
- Each short is cut, cropped and subtitled in a single encode, with VideoToolbox on Apple Silicon, NVENC on NVIDIA and `libx264` elsewhere.
- Only the audio of the selected clips is sent to Gemini. If that fails, the short is still made with one subtitle color.

Run the tests with `uv run pytest`.
