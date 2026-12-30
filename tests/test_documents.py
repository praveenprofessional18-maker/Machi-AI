import pytest

from machi_ai.documents import DocumentEngine
from machi_ai.tools import ToolError


def test_new_folder_has_no_documents(tmp_path):
    assert DocumentEngine(tmp_path).list_documents() == []


def test_only_allowed_extensions_are_listed(tmp_path):
    engine = DocumentEngine(tmp_path)
    (tmp_path / "a.txt").write_text("hi", encoding="utf-8")
    (tmp_path / "b.exe").write_text("no", encoding="utf-8")

    assert [item["filename"] for item in engine.list_documents()] == ["a.txt"]


@pytest.mark.parametrize("name", ["../a.txt", "a.exe", ""])
def test_bad_filenames_are_rejected(tmp_path, name):
    with pytest.raises(ToolError):
        DocumentEngine(tmp_path).upload(name, "data")