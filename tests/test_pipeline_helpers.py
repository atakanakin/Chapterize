import pytest

from domain.paths import Paths


@pytest.fixture
def data_root(tmp_path):
    old = Paths._root
    Paths.configure(tmp_path / "data")
    yield tmp_path / "data"
    Paths.configure(old)


def test_cleanup_creates_missing_data_dir(data_root):
    from utils.cleanup import cleanup_data_dir

    cleanup_data_dir()
    assert data_root.is_dir()


@pytest.mark.parametrize("text", ['{"a": 1}', '```json\n{"a": 1}\n```', '```\n{"a": 1}\n```'])
def test_extract_json_accepts_plain_and_fenced_replies(text):
    from utils.llm_helper import extract_json

    assert extract_json(text) == {"a": 1}
