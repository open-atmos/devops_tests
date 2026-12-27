"""utilities to ensure all TO-DO comments in the code are annotated
with an id of an open GitHub issue"""

import asyncio
import json
import os
import re

import pytest
from binaryornot.check import is_binary
from ghapi.all import GhApi, paged

from hooks.utils import find_files  # TODO #73

_BINARY_MIME_TYPES = (
    "image/png",
    "image/jpeg",
    "image/gif",
    "image/webp",
    "application/pdf",
    "application/octet-stream",
)
_INLINE_BINARY = re.compile(
    r"(?<![\w.+-])data:(?:"
    + "|".join(_BINARY_MIME_TYPES)
    + r");base64,[A-Za-z0-9+/]+={0,2}",
    re.IGNORECASE,
)


def _text_lines(value):
    """Check logical lines independently, even in a single-line JSON document."""
    if isinstance(value, str):
        yield from _INLINE_BINARY.sub(" ", value).splitlines()
    elif isinstance(value, list):
        for item in value:
            yield from _text_lines(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _text_lines(item)


def _remove_binary_data(bundle):
    """Only the direct entries of a notebook MIME bundle describe its payloads."""
    for mime_type in _BINARY_MIME_TYPES:
        bundle.pop(mime_type, None)


def _notebook_lines(file):
    try:
        notebook = json.load(file)
        for cell in notebook["cells"]:
            for output in cell.get("outputs", []):
                _remove_binary_data(output.get("data", {}))
            for attachment in cell.get("attachments", {}).values():
                _remove_binary_data(attachment)
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError):
        # Keep the original line scan for malformed notebooks.
        file.seek(0)
        return file
    return _text_lines(notebook)


def _grep(filepath, regex):
    reg_obj = re.compile(regex)
    res = []
    with open(filepath, encoding="utf8") as file_lines:
        lines = (
            _notebook_lines(file_lines)
            if str(filepath).endswith(".ipynb")
            else file_lines
        )
        for line in lines:
            if reg_obj.match(line):
                res.append(line)
    return res


@pytest.fixture(
    params=find_files(),
    name="git_tracked_file",
)
def _git_tracked_file(request):
    return request.param


@pytest.fixture(scope="session", name="gh_issues")
def _gh_issues():
    async def fetch_issues():
        res = {}
        owner, repo = os.environ["GITHUB_REPOSITORY"].split("/")
        api = GhApi(
            owner=owner,
            repo=repo,
            token=os.environ["GH_TOKEN"],
        )
        pages = paged(
            api.issues.list_for_repo,  # pylint: disable=no-member
            owner=owner,
            repo=repo,
            state="all",
            per_page=100,
        )
        async for page in pages:  # pylint: disable=not-an-iterable
            for item in page.items:
                res[item.number] = item.state
        return res

    return asyncio.run(fetch_issues())


def test_todos_annotated(git_tracked_file, gh_issues):
    """raises assertion errors if a (TODO|FIXME) is not annotated or if the annotation
    does not point to an open issue"""
    if is_binary(git_tracked_file):
        pytest.skip("binary file")
    for line in _grep(git_tracked_file, r".*(TODO|FIXME).*"):
        if "(TODO|FIXME)" in line:
            continue
        match = re.search(r"(TODO|FIXME) #(\d+)", line)
        if match is None:
            raise AssertionError(f"(TODO|FIXME) not annotated with issue id ({line})")
        giving_up_with_hope_other_builds_did_it = len(gh_issues) == 0
        if not giving_up_with_hope_other_builds_did_it:
            number = int(match.group(2))
            if number not in gh_issues.keys():
                raise AssertionError(
                    f"(TODO|FIXME) annotated with non-existent id ({line})"
                )
            if gh_issues[number] != "open":
                raise AssertionError(
                    f"(TODO|FIXME) remains for a non-open issue ({line})"
                )
