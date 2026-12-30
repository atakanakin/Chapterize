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
  - Applies **Contextual Coloring** to speakers based on talk-time rank (e.g., Main Speaker = White, Secondary = Gold).
- **Production:** Outputs final short videos ready for publishing.

## Additional Features

- **Lock Mechanism**: Ensures only one instance of the pipeline runs at a time by creating a lock file in the data directory. If a lock file exists, the pipeline raises an error to prevent conflicts.
- **Automatic Cleanup**: Before starting, the pipeline checks for the lock file. If absent, it cleans all files and subdirectories in the data directory to ensure a fresh start.
- **Final Output Directory**: After processing, all generated short videos are moved from the internal shorts directory to a `final` directory located in the parent folder of the working directory, keeping outputs organized and accessible.

---

## Requirements

- Python **3.12**
- `uv` ([https://docs.astral.sh/uv/](https://docs.astral.sh/uv/))
- **Google Gemini API Key** (picks the clips, finds the facecam and the speakers; the free tier is enough)
- [Deno](https://deno.com) (`yt-dlp` needs it to download from YouTube)
- An Apple Silicon Mac or x86-64 Linux. On other platforms, build TinyASR first with `scripts/build_tinyasr.sh` (needs Rust).

ffmpeg does not have to be installed: a build with subtitle support comes with the dependencies.

Required font:

- `assets/fonts/Montserrat-Black.ttf` (already under assets/fonts)

---

## Setup

1. **Install Dependencies:**

   ```bash
   uv python pin 3.12
   uv sync
   ```

2. **Models:** Nothing to do. The first run downloads them to `~/.cache/chapterize`.

---

## Environment Variables

Copy the example file:

```bash
cp example.env .env
```

Fill in `.env`:

```env
GEMINI_API_KEY=YOUR_GEMINI_API_KEY
GEMINI_MODEL=gemini-helium,gemini-4-hydrogen
GEMINI_VISION_MODEL=gemini-3.5-flash-lite,gemini-helium
ENGAGEMENT_THRESHOLD=0.65
```

Only the key is required. The others show the defaults:

- `GEMINI_MODEL`: Picks the clips from the transcript, one request per video.
- `GEMINI_VISION_MODEL`: Finds the facecam in three frames, one request per video, and the speakers, one request per clip.
- `ENGAGEMENT_THRESHOLD`: Clips that score lower are not rendered.

Both model settings take [model ids](https://aistudio.google.com/docs/models) in order of preference. The next one is used when a model is out of quota, overloaded or retired.

Google does not publish the free limits for these models. In December 2026, users reported about 20 requests a day for Helium and for Hydrogen, and 500 for Flash-Lite. Your own limits are in [AI Studio](https://aistudio.google.com/rate-limit). On the free tier, Google may use what you send to improve its products.

---

## Run

```bash
uv run main.py --video "https://www.youtube.com/watch?v=VIDEO_ID"
```

Options:

- `--lang`: Language spoken in the video. Default: `tr`. Another language downloads its own 30-38 MB model.
- `--speakers`: Maximum number of speakers. It is estimated when omitted.
- `--light`: Spends less CPU on encoding, for small servers. Shorts are 1080x1920 either way.

`--video` also accepts a local video file.

### Small servers

With `--light`, the pipeline runs on a server with 1 GB of RAM and no swap. On an Oracle Cloud micro instance, rendering takes about 3 seconds per second of video and leaves 500 MB of memory free. An M2 Mac renders about 6 times faster than real time.

YouTube often blocks data center addresses with "Sign in to confirm you're not a bot". In that case, download the video elsewhere and pass the file:

```bash
uv run main.py --video ~/video.mp4 --light
```

Run the tests with `uv run pytest`.

Default output directories:

- Audio → `data/audio`
- Transcript → `data/transcript`
- Chapter → `data/chapter`
- Subtitle → `data/subtitle`
- Video → `data/video`
- Intermediate shorts → `data/short` (moved to final directory after processing)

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

## Output

For each generated short:

```
../final/ (parent directory of working directory)
├── {video_id}_{index}.mp4
├── {video_id}_{index}.txt   # chapter title
```

Intermediate files are stored in `data/` subdirectories and cleaned up after processing.

---

## Notes

- **TinyASR library:** `native/` holds the compiled library (Apache-2.0, see `native/LICENSE-tinyasr`). Its commit is pinned in `scripts/build_tinyasr.sh` and must match the one in `utils/model_store.py`.
- **Rendering:** Each short is cut, cropped and subtitled in a single encode. The encoder is picked per machine: VideoToolbox on Apple Silicon, NVENC on NVIDIA, otherwise `libx264`.
- **Speakers:** Only the audio of the selected clips is sent to Gemini, not the whole video. If that fails, the short is still made with one subtitle color.
- **Orchestration:** The entire pipeline logic lives in `run.py`.
