import os
from pathlib import Path
from typing import Callable, Dict, List, Optional

import numpy as np
import sherpa_onnx

from utils.media import load_samples
from utils.model_store import get_diarization_models
from utils.transcript_format import Turn

# Higher merges similar voices, lower splits them. Only used when the count is unknown.
CLUSTER_THRESHOLD = 0.6


Cluster = Callable[[Optional[int]], List[Turn]]


def limit_speakers(cluster: Cluster, max_speakers: Optional[int]) -> List[Turn]:
    """Estimates the speakers, and clusters again if there are more than allowed."""
    turns = cluster(None)
    if max_speakers and len({speaker for _, _, speaker in turns}) > max_speakers:
        turns = cluster(max_speakers)
    return turns


def diarize_speakers(
    audio_path: Path, start: float, end: float, max_speakers: Optional[int] = None
) -> List[Turn]:
    """Finds who speaks when between start and end. Turn times count from the file start."""
    samples = load_samples(audio_path, start, end)
    turns = limit_speakers(lambda count: _cluster(samples, count), max_speakers)
    return [(start + a, start + b, speaker) for a, b, speaker in turns]


def _cluster(samples: np.ndarray, num_speakers: Optional[int]) -> List[Turn]:
    segmentation, embedding = get_diarization_models()
    threads = min(4, os.cpu_count() or 1)
    config = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(
                model=str(segmentation)
            ),
            num_threads=threads,
        ),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(
            model=str(embedding), num_threads=threads
        ),
        clustering=sherpa_onnx.FastClusteringConfig(
            num_clusters=num_speakers or -1, threshold=CLUSTER_THRESHOLD
        ),
        min_duration_on=0.3,
        min_duration_off=0.5,
    )
    if not config.validate():
        raise RuntimeError("Invalid speaker diarization configuration")

    result = sherpa_onnx.OfflineSpeakerDiarization(config).process(samples)

    # sherpa-onnx numbers speakers arbitrarily, so renumber them by first appearance.
    order: Dict[int, int] = {}
    return [
        (t.start, t.end, order.setdefault(t.speaker, len(order)))
        for t in result.sort_by_start_time()
    ]
