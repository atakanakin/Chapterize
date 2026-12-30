import pytest

from domain.paths import Paths


@pytest.fixture
def data_root(tmp_path):
    old = Paths._root
    Paths.configure(tmp_path / "data")
    yield tmp_path / "data"
    Paths.configure(old)


def test_local_file_is_linked_under_a_safe_name(data_root, tmp_path):
    from service.local_source import link_local_file

    source = tmp_path / "Yayın'ın 1. bölümü.mp4"
    source.write_bytes(b"video")
    link = link_local_file(source)
    assert link.name == "Yayın_ın_1_bölümü.mp4"
    assert link.read_bytes() == b"video"


def test_cleanup_keeps_the_original_of_a_linked_file(data_root, tmp_path):
    from service.local_source import link_local_file
    from utils.cleanup import cleanup_data_dir

    source = tmp_path / "clip.mp4"
    source.write_bytes(b"video")
    link = link_local_file(source)
    cleanup_data_dir()
    assert not link.exists() and source.read_bytes() == b"video"


def test_file_inside_the_wiped_directory_is_refused(data_root):
    from service.local_source import find_local_file

    data_root.mkdir()
    (data_root / "clip.mp4").write_bytes(b"video")
    with pytest.raises(ValueError, match="clip.mp4"):
        find_local_file(str(data_root / "clip.mp4"))


def test_url_is_not_a_local_file(data_root):
    from service.local_source import find_local_file

    assert find_local_file("https://www.youtube.com/watch?v=abc") is None
