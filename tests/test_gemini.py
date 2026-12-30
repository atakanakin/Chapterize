"""Runs the real google-genai client against a local stand-in for the Gemini API."""

import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image

from domain.paths import Paths
from model.streamer import StreamerBBox
from utils import llm_helper


class GeminiStub:
    """Replies per model: a dict is sent as the model's JSON, an int as an HTTP error."""

    def __init__(self):
        self.replies = {}
        self.requests = []

    def handle(self, request):
        self.requests.append(request)
        reply = self.replies[request["model"]]
        if isinstance(reply, int):
            return reply, {"error": {"code": reply, "message": "stub error"}}
        text = {"type": "text", "text": json.dumps(reply)}
        step = {"type": "model_output", "content": [text]}
        return 200, {"id": "1", "status": "completed", "steps": [step]}


@pytest.fixture
def gemini(monkeypatch):
    stub = GeminiStub()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            status, reply = stub.handle(json.loads(body))
            payload = json.dumps(reply).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
    monkeypatch.setattr(llm_helper, "GEMINI_API_KEY", "test-key")
    monkeypatch.setitem(
        llm_helper.HTTP_OPTIONS, "base_url", f"http://127.0.0.1:{server.server_port}"
    )
    monkeypatch.setitem(llm_helper.HTTP_OPTIONS, "retry_options", {"attempts": 1})
    yield stub
    server.shutdown()
    server.server_close()


@pytest.fixture
def transcript(tmp_path):
    old = Paths._root
    Paths.configure(tmp_path / "data")
    segments = [
        {"start": i * 10.0, "end": i * 10.0 + 9.5, "text": f"cümle {i}"}
        for i in range(40)
    ]
    path = tmp_path / "video.sentence.json"
    path.write_text(json.dumps({"language": "tr", "segments": segments}))
    yield path
    Paths.configure(old)


def clip(first_line, last_line, score=0.8, title="başlık"):
    return {
        "first_line": first_line,
        "last_line": last_line,
        "title": title,
        "engagement_score": score,
    }


def chapterize(transcript, monkeypatch, models=("a",)):
    from service import chapterize_transcript as service

    monkeypatch.setattr(service, "GEMINI_MODELS", list(models))
    path = service.chapterize_transcript(transcript)
    return json.loads(path.read_text(encoding="utf-8"))["chapters"]


def test_clip_times_come_from_the_transcript_lines(gemini, transcript, monkeypatch):
    gemini.replies["a"] = {"clips": [clip(2, 5)]}

    assert chapterize(transcript, monkeypatch) == [
        {"title": "başlık", "start": 20.0, "end": 59.5, "engagement_score": 0.8}
    ]


def test_model_sees_numbered_lines_and_separate_instructions(
    gemini, transcript, monkeypatch
):
    gemini.replies["a"] = {"clips": [clip(2, 5)]}
    chapterize(transcript, monkeypatch)

    request = gemini.requests[0]
    assert "3 [30.0-39.5] cümle 3" in request["input"]
    assert "cümle" not in request["system_instruction"]
    assert request["store"] is False
    assert "temperature" not in json.dumps(request)


@pytest.mark.parametrize(
    "bad",
    [clip(5, 2), clip(38, 40), clip(-1, 3), clip(0, 25)],
    ids=["reversed", "past the end", "negative", "longer than a Short"],
)
def test_unusable_clips_are_dropped(gemini, transcript, monkeypatch, bad):
    gemini.replies["a"] = {"clips": [bad, clip(30, 33)]}

    assert [c["start"] for c in chapterize(transcript, monkeypatch)] == [300.0]


def test_best_of_overlapping_clips_wins_and_order_follows_the_video(
    gemini, transcript, monkeypatch
):
    gemini.replies["a"] = {
        "clips": [clip(20, 23, 0.7), clip(2, 6, 0.6), clip(5, 9, 0.9)]
    }

    assert [c["start"] for c in chapterize(transcript, monkeypatch)] == [50.0, 200.0]


@pytest.mark.parametrize("status", [429, 503, 404])
def test_next_model_is_used_when_one_is_unavailable(
    gemini, transcript, monkeypatch, status
):
    gemini.replies = {"a": status, "b": {"clips": [clip(2, 5)]}}

    assert len(chapterize(transcript, monkeypatch, ["a", "b"])) == 1
    assert [r["model"] for r in gemini.requests] == ["a", "b"]


def test_rejected_request_is_not_repeated_on_another_model(
    gemini, transcript, monkeypatch
):
    gemini.replies = {"a": 400, "b": {"clips": [clip(2, 5)]}}

    with pytest.raises(Exception, match="400"):
        chapterize(transcript, monkeypatch, ["a", "b"])


def test_error_reaches_the_user_when_no_model_is_available(
    gemini, transcript, monkeypatch
):
    gemini.replies = {"a": 429, "b": 429}

    with pytest.raises(Exception, match="429"):
        chapterize(transcript, monkeypatch, ["a", "b"])


def detect(tmp_path, monkeypatch):
    from service import detect_streamer as service

    monkeypatch.setattr(service, "GEMINI_VISION_MODELS", ["v"])
    frame = tmp_path / "frame.jpg"
    Image.new("RGB", (64, 36)).save(frame)
    return service.detect_streamer([frame, frame])


def test_facecam_box_is_converted_from_gemini_coordinates(
    gemini, tmp_path, monkeypatch
):
    # Gemini boxes are [ymin, xmin, ymax, xmax] on a 0-1000 scale.
    gemini.replies["v"] = {"box_2d": [600, 700, 1000, 950]}

    box = detect(tmp_path, monkeypatch)

    assert box == StreamerBBox(x=0.7, y=0.6, width=0.25, height=0.4)
    parts = gemini.requests[0]["input"][0]["content"]
    assert [p.get("mime_type") for p in parts] == ["image/jpeg", "image/jpeg", None]


@pytest.mark.parametrize("box", [[], [600, 700, 600, 950], [0, 0, 1200, 500]])
def test_missing_or_impossible_facecam_box_means_no_facecam(
    gemini, tmp_path, monkeypatch, box
):
    gemini.replies["v"] = {"box_2d": box}

    assert detect(tmp_path, monkeypatch) is None


def test_no_good_clip_is_reported_clearly(gemini, transcript, monkeypatch):
    from domain.audio import Audio
    from service import chapterize_transcript as service

    monkeypatch.setattr(service, "GEMINI_MODELS", ["a"])
    gemini.replies["a"] = {"clips": [clip(2, 5, score=0.1)]}
    audio = Audio("video.webm")
    audio._sentence_json_path = transcript

    with pytest.raises(RuntimeError, match="ENGAGEMENT_THRESHOLD"):
        audio.chapterize()


@pytest.fixture
def speech(tmp_path):
    path = tmp_path / "video.wav"
    source = ["-f", "lavfi", "-i", "sine=duration=60"]
    subprocess.run([get_ffmpeg_exe(), "-v", "error", *source, path], check=True)
    return path


def label(*speakers):
    lines = [{"line": i, "speaker": s} for i, s in enumerate(speakers)]
    return {"lines": lines}


def test_speakers_are_found_for_the_lines_of_the_clip(
    gemini, transcript, speech, monkeypatch
):
    from service import identify_speakers as service

    monkeypatch.setattr(service, "GEMINI_VISION_MODELS", ["v"])
    gemini.replies["v"] = label(0, 1, 0)

    turns = service.identify_speakers(speech, transcript, 20.0, 49.5, max_speakers=2)

    assert turns == [(20.0, 29.5, 0), (30.0, 39.5, 1), (40.0, 49.5, 0)]
    audio, text = gemini.requests[0]["input"][0]["content"]
    assert audio["mime_type"] == "audio/mp3"
    assert "1 [10.0-19.5] cümle 3" in text["text"]
    assert "at most 2" in text["text"]


def test_shorts_still_get_subtitles_when_speakers_are_unavailable(
    gemini, transcript, speech, monkeypatch, capsys
):
    from domain.audio import Audio
    from model.chapter import Chapter
    from service import identify_speakers as service

    monkeypatch.setattr(service, "GEMINI_VISION_MODELS", ["v"])
    gemini.replies["v"] = 429
    words = transcript.with_name("video.word.json")
    word = {"text": "cümle", "start": 21.0, "end": 22.0}
    words.write_text(json.dumps({"language": "tr", "words": [word]}))
    audio = Audio(speech)
    audio._sentence_json_path, audio._word_json_path = transcript, words
    audio.chapters = [Chapter("a", 20.0, 49.5, 0.9)]

    audio.generate_subtitles()

    assert "CÜMLE" in audio.shorts[0].subtitle_path.read_text(encoding="utf-8")
    assert "429" in capsys.readouterr().out
