def test_estimate_within_the_limit_is_kept():
    from service.diarize_speakers import limit_speakers

    turns = [(0.0, 1.0, 0)]
    assert limit_speakers(lambda count: turns, max_speakers=2) == turns


def test_estimate_over_the_limit_is_clustered_again_with_the_limit():
    from service.diarize_speakers import limit_speakers

    def cluster(count):
        return [(float(i), i + 1.0, i) for i in range(count or 5)]

    assert len(limit_speakers(cluster, max_speakers=2)) == 2
    assert len(limit_speakers(cluster, max_speakers=None)) == 5
