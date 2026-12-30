import os
from typing import Dict, List, Optional

import numpy as np
import sherpa_onnx

from utils.model_store import get_diarization_models
from utils.transcript_format import Turn

# Higher merges similar voices, lower splits them. Only used when the count is unknown.
CLUSTER_THRESHOLD = 0.6


def diarize_speakers(samples: np.ndarray, num_speakers: Optional[int] = None) -> List[Turn]:
    """Finds who speaks when. Pass num_speakers when it is known: it is more reliable."""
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
