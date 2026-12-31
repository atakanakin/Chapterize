"""Runs the real google-genai client against a local stand-in for the Gemini API."""

import json
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
from imageio_ffmpeg import get_ffmpeg_exe

from chapterize.ai.clip_listener import ClipListener
from chapterize.ai.clip_selector import ClipSelector
from chapterize.ai.facecam_finder import FacecamFinder
from chapterize.ai.gemini import GeminiClient
from chapterize.models import Box, Clip, Transcript, Word


class GeminiStub:
    """Replies per model: a dict is sent as the model's JSON, an int as an HTTP error."""

    def __init__(self):
        self.replies = {}
        self.requests = []
        self.client = None

    def handle(self, request):
        self.requests.append(request)
        reply = self.replies[request["model"]]
        if isinstance(reply, int):
            return reply, {"error": {"code": reply, "message": "stub error"}}
        text = {"type": "text", "text": json.dumps(reply)}
        step = {"type": "model_output", "content": [text]}
        return 200, {"id": "1", "status": "completed", "steps": [step]}


@pytest.fixture
def gemini():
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
    url = f"http://127.0.0.1:{server.server_port}"
    options = {"base_url": url, "retry_options": {"attempts": 1}}
    stub.client = GeminiClient("test-key", options)
    yield stub
    server.shutdown()
    server.server_close()


@pytest.fixture
def transcript():
    """Forty sentences of 9.5 seconds, one every ten seconds."""
    return Transcript("tr", [Word(f"cümle{i}.", i * 10.0, i * 10 + 9.5) for i in range(40)])


def clip(first_line, last_line, score=0.8, title="başlık"):
    return {
        "first_line": first_line,
        "last_line": last_line,
        "title": title,
        "engagement_score": score,
    }


def select(gemini, transcript, models=("a",)):
    return ClipSelector(gemini.client, list(models), threshold=0.5).select(transcript)


def test_clip_times_come_from_the_transcript_lines(gemini, transcript):
    gemini.replies["a"] = {"clips": [clip(2, 5)]}
    assert select(gemini, transcript) == [Clip("başlık", 20.0, 59.5, 0.8)]


def test_model_sees_numbered_lines_and_separate_instructions(gemini, transcript):
    gemini.replies["a"] = {"clips": [clip(2, 5)]}
    select(gemini, transcript)

    request = gemini.requests[0]
    assert "3 [30.0-39.5] cümle3." in request["input"]
    assert "cümle" not in request["system_instruction"]
    assert request["store"] is False


@pytest.mark.parametrize(
    "bad",
    [clip(5, 2), clip(38, 40), clip(-1, 3), clip(0, 25), clip(2, 5, score=0.4)],
    ids=["reversed", "past the end", "negative", "longer than a Short", "low score"],
)
def test_unusable_clips_are_dropped(gemini, transcript, bad):
    gemini.replies["a"] = {"clips": [bad, clip(30, 33)]}
    assert [c.start for c in select(gemini, transcript)] == [300.0]


def test_best_of_overlapping_clips_wins_and_order_follows_the_video(gemini, transcript):
    clips = [clip(20, 23, 0.7), clip(2, 6, 0.6), clip(5, 9, 0.9)]
    gemini.replies["a"] = {"clips": clips}
    assert [c.start for c in select(gemini, transcript)] == [50.0, 200.0]


def test_silent_video_is_not_sent(gemini):
    assert select(gemini, Transcript("tr", [])) == []
    assert gemini.requests == []


@pytest.mark.parametrize("status", [429, 503, 404])
def test_next_model_is_used_when_one_is_unavailable(gemini, transcript, status):
    gemini.replies = {"a": status, "b": {"clips": [clip(2, 5)]}}
    assert len(select(gemini, transcript, ["a", "b"])) == 1
    assert [r["model"] for r in gemini.requests] == ["a", "b"]


def test_rejected_request_is_not_repeated_on_another_model(gemini, transcript):
    gemini.replies = {"a": 400, "b": {"clips": [clip(2, 5)]}}
    with pytest.raises(Exception, match="400"):
        select(gemini, transcript, ["a", "b"])


def test_error_is_raised_when_no_model_is_available(gemini, transcript):
    gemini.replies = {"a": 429, "b": 429}
    with pytest.raises(Exception, match="429"):
        select(gemini, transcript, ["a", "b"])


@pytest.fixture
def media(tmp_path):
    path = tmp_path / "v.mp4"
    graph = ["-f", "lavfi", "-i", "color=blue:size=64x36:rate=2:duration=60"]
    tone = ["-f", "lavfi", "-i", "sine=duration=60"]
    cmd = [get_ffmpeg_exe(), "-v", "error", *graph, *tone, "-shortest", path]
    subprocess.run(cmd, check=True)
    return path


def test_facecam_box_is_converted_from_gemini_coordinates(gemini, media):
    # Gemini boxes are [ymin, xmin, ymax, xmax] on a 0-1000 scale.
    gemini.replies["v"] = {"box_2d": [600, 700, 1000, 950]}
    assert FacecamFinder(gemini.client, ["v"]).find(media) == Box(0.7, 0.6, 0.25, 0.4)
    parts = gemini.requests[0]["input"][0]["content"]
    assert [p.get("mime_type") for p in parts] == ["image/jpeg"] * 3 + [None]


@pytest.mark.parametrize("box", [[], [600, 700, 600, 950], [0, 0, 1200, 500]])
def test_missing_or_impossible_box_means_no_facecam(gemini, media, box):
    gemini.replies["v"] = {"box_2d": box}
    assert FacecamFinder(gemini.client, ["v"]).find(media) is None


def heard(*speakers, suspects=()):
    lines = [{"line": i, "speaker": s} for i, s in enumerate(speakers)]
    words = [{"word": w, "meaning": "", "vulgar": v} for w, v in suspects]
    return {"lines": lines, "suspects": words}


def test_speakers_are_found_for_the_lines_of_the_clip(gemini, transcript, media):
    gemini.replies["v"] = heard(0, 1, 0)

    listener = ClipListener(gemini.client, ["v"])
    notes = listener.listen(media, transcript, Clip("", 20.0, 49.5, 1), max_speakers=2)

    assert notes.turns == [(20.0, 29.5, 0), (30.0, 39.5, 1), (40.0, 49.5, 0)]
    audio, text = gemini.requests[0]["input"][0]["content"]
    assert audio["mime_type"] == "audio/mp3"
    assert "1 [10.0-19.5] cümle3." in text["text"]
    assert "at most 2" in text["text"]


def test_only_words_with_a_vulgar_meaning_are_swear_words(gemini, transcript, media):
    gemini.replies["v"] = heard(0, suspects=[("siktir", True), ("sikke", False)])
    listener = ClipListener(gemini.client, ["v"])
    notes = listener.listen(media, transcript, Clip("", 20.0, 29.5, 1))
    assert notes.swear_words == {"siktir"}
