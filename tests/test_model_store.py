import gzip

import pytest


def test_turkish_uses_turkish_azerbaijani_pack():
    from chapterize.speech.model_store import pack_for_language

    assert pack_for_language("tr") == "tr-az"


def test_unknown_language_is_rejected_with_its_name():
    from chapterize.speech.model_store import pack_for_language

    with pytest.raises(ValueError, match="xx"):
        pack_for_language("xx")


def test_download_unpacks_once_and_reuses_the_file(tmp_path):
    from chapterize.speech.model_store import fetch

    source = tmp_path / "m.gz"
    source.write_bytes(gzip.compress(b"weights"))
    dest = tmp_path / "cache" / "m"
    fetch(source.as_uri(), dest, gzip.decompress)
    source.unlink()
    assert fetch(source.as_uri(), dest, gzip.decompress).read_bytes() == b"weights"


def test_corrupt_download_leaves_no_file_behind(tmp_path):
    from chapterize.speech.model_store import fetch

    source = tmp_path / "m.gz"
    source.write_bytes(b"not gzip")
    dest = tmp_path / "cache" / "m"
    with pytest.raises(gzip.BadGzipFile):
        fetch(source.as_uri(), dest, gzip.decompress)
    assert list(dest.parent.iterdir()) == []
