"""Check notebook annotations without querying GitHub."""

import json

import pytest
from test_todos_annotated import test_todos_annotated as check_file

# Build markers at runtime because this checker also scans its own tests.
_MARKER = "TO" + "DO"
_PAYLOAD = "iVBORw0KGgoA" + _MARKER


@pytest.mark.parametrize(
    "cell",
    [
        {"outputs": [{"data": {"image/png": _PAYLOAD}}]},
        {"attachments": {"photo.jpg": {"image/jpeg": [_PAYLOAD, "AAAA"]}}},
        {"source": [f"![example](data:image/png;base64,{_PAYLOAD})"]},
    ],
)
def test_notebook_binary_data(tmp_path, cell):
    """Binary values in outputs, attachments and inline images are not comments."""
    path = tmp_path / "example.ipynb"
    path.write_text(json.dumps({"cells": [cell]}, indent=2), encoding="utf8")
    check_file(str(path), {})


def test_escaped_mime_type(tmp_path):
    """MIME type keys can contain a JSON-escaped slash."""
    path = tmp_path / "example.ipynb"
    cell = {"outputs": [{"data": {"image/png": _PAYLOAD}}]}
    text = json.dumps({"cells": [cell]}).replace("/", r"\/")
    path.write_text(text, encoding="utf8")
    check_file(str(path), {})


@pytest.mark.parametrize(
    "cell",
    [
        {"source": [f"# {_MARKER} write tests"]},
        {"source": [f'example = {{"image/png": "{_MARKER}"}}']},
        {"source": [f"metadata:note;base64,{_MARKER} fix this"]},
        {"metadata": {"image/png": _MARKER}},
        {"outputs": [{"data": {"text/plain": _MARKER}}]},
        {"outputs": [{"data": {"image/svg+xml": f"<text>{_MARKER}</text>"}}]},
        {"outputs": [{"data": {"application/json": {"image/png": _MARKER}}}]},
    ],
)
def test_notebook_text_next_to_binary_data(tmp_path, cell):
    """Keep real comments even when a notebook is serialized on a single line."""
    path = tmp_path / "example.ipynb"
    cells = [{"outputs": [{"data": {"image/png": _PAYLOAD}}]}, cell]
    path.write_text(json.dumps({"cells": cells}), encoding="utf8")
    with pytest.raises(AssertionError, match="not annotated with issue id") as error:
        check_file(str(path), {})
    assert _PAYLOAD not in str(error.value)


@pytest.mark.parametrize(
    "source",
    [
        [f"# {_MARKER} #123\n", f"# {_MARKER} missing issue"],
        f"# {_MARKER} #123\n# {_MARKER} missing issue",
    ],
)
def test_notebook_annotations_checked_per_line(tmp_path, source):
    """An annotated line must not hide an unannotated one in compact JSON."""
    path = tmp_path / "example.ipynb"
    path.write_text(json.dumps({"cells": [{"source": source}]}), encoding="utf8")
    with pytest.raises(AssertionError, match="not annotated with issue id"):
        check_file(str(path), {123: "open"})


def test_notebook_issue_state(tmp_path):
    """An encoded image must not affect the state check for a real annotation."""
    path = tmp_path / "example.ipynb"
    comment = "FIX" + "ME #123"
    cell = {"source": [f"![example](data:image/png;base64,{_PAYLOAD}) {comment}"]}
    path.write_text(json.dumps({"cells": [cell]}), encoding="utf8")
    check_file(str(path), {123: "open"})
    with pytest.raises(AssertionError, match="non-open issue"):
        check_file(str(path), {123: "closed"})


@pytest.mark.parametrize("name", ["example.json", "broken.ipynb"])
def test_plain_files_still_checked(tmp_path, name):
    """Ordinary files and malformed notebooks use the original line scanner."""
    path = tmp_path / name
    text = json.dumps({"image/png": _PAYLOAD})
    path.write_text(text if name.endswith(".json") else text[:-1], encoding="utf8")
    with pytest.raises(AssertionError, match="not annotated with issue id"):
        check_file(str(path), {})
