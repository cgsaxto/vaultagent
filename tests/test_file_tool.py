"""Security and portability contracts for the configurable read_file sandbox."""

from __future__ import annotations

from pathlib import Path

import pytest

from vaultagent.tools import build_default_registry
from vaultagent.tools.file_tool import make_read_file_tool


def _handler(root: Path):
    return make_read_file_tool(root).handler


def test_reads_relative_and_in_root_absolute_utf8_paths(tmp_path: Path) -> None:
    document = tmp_path / "note.txt"
    document.write_text("safe text\n", encoding="utf-8")
    read_file = _handler(tmp_path)

    assert read_file("note.txt") == "safe text\n"
    assert read_file(str(document)) == "safe text\n"


@pytest.mark.parametrize("requested", ("../outside.txt", "../../outside.txt"))
def test_rejects_path_traversal(tmp_path: Path, requested: str) -> None:
    with pytest.raises(PermissionError, match="escapes allowed root"):
        _handler(tmp_path)(requested)


def test_rejects_absolute_path_outside_root(tmp_path: Path) -> None:
    outside = tmp_path.parent / "outside.txt"

    with pytest.raises(PermissionError, match="escapes allowed root"):
        _handler(tmp_path)(str(outside))


def test_rejects_symlink_escape(tmp_path: Path) -> None:
    allowed = tmp_path / "allowed"
    allowed.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("must not be returned", encoding="utf-8")
    (allowed / "escape.txt").symlink_to(outside)

    with pytest.raises(PermissionError, match="escapes allowed root"):
        _handler(allowed)("escape.txt")


@pytest.mark.parametrize("kind", ("missing", "directory"))
def test_rejects_non_regular_files(tmp_path: Path, kind: str) -> None:
    requested = tmp_path / kind
    if kind == "directory":
        requested.mkdir()

    with pytest.raises(FileNotFoundError, match="not a regular file"):
        _handler(tmp_path)(kind)


def test_rejects_files_over_one_megabyte(tmp_path: Path) -> None:
    (tmp_path / "large.txt").write_bytes(b"x" * 1_000_001)

    with pytest.raises(ValueError, match="file too large"):
        _handler(tmp_path)("large.txt")


@pytest.mark.parametrize(
    ("payload", "message"),
    (
        (b"text\x00tail", "binary file rejected"),
        (b"\xff\xfe", "not valid UTF-8"),
    ),
)
def test_rejects_binary_and_non_utf8_content(
    tmp_path: Path,
    payload: bytes,
    message: str,
) -> None:
    (tmp_path / "unsafe.bin").write_bytes(payload)

    with pytest.raises(ValueError, match=message):
        _handler(tmp_path)("unsafe.bin")


def test_default_registry_uses_injected_root(tmp_path: Path) -> None:
    (tmp_path / "registered.txt").write_text("registry root", encoding="utf-8")
    registry = build_default_registry(read_file_root=tmp_path)

    assert (
        registry.execute("read_file", {"path": "registered.txt"})
        == "registry root"
    )
