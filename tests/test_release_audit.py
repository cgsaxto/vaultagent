"""Tests for the redacted, offline public-release exposure audit."""

from __future__ import annotations

import subprocess
import zlib
from pathlib import Path

from scripts.audit_public_release import (
    audit_current,
    audit_directory,
    audit_history,
    render_text,
    scan_blob,
    scan_text,
)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    payload = chunk_type + data
    return (
        len(data).to_bytes(4, "big")
        + payload
        + (zlib.crc32(payload) & 0xFFFFFFFF).to_bytes(4, "big")
    )


def _png_with_text_metadata() -> bytes:
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", b"\0" * 13)
        + _png_chunk(b"tEXt", b"Author\0private")
        + _png_chunk(b"IEND", b"")
    )


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )


def test_text_findings_are_redacted() -> None:
    private_email = "owner@" + "private.invalid"
    railway_host = "service." + "up.railway.app"
    home_path = "/" + "Users" + "/private-user/project"
    data = f"{private_email}\nhttps://{railway_host}\n{home_path}\n".encode()

    findings = scan_text(data, path="notes.txt", location="current")
    rendered = render_text("current", findings)

    assert {finding.rule for finding in findings} == {
        "email",
        "home_path",
        "railway_domain",
    }
    assert private_email not in rendered
    assert railway_host not in rendered
    assert home_path not in rendered
    assert all(len(finding.fingerprint) == 16 for finding in findings)


def test_documentation_domains_are_allowed() -> None:
    data = (
        b"owner@example.com test@example.org bot@users.noreply.github.com "
        b"noreply@github.com "
        b"postgresql://user:password@db.internal:5432/database"
    )
    assert scan_text(data, path="test.txt", location="current") == []


def test_only_the_official_github_committer_address_is_allowed() -> None:
    findings = scan_text(
        b"person@" + b"github.com",
        path="<git-metadata>",
        location="current",
    )

    assert [finding.rule for finding in findings] == ["email"]


def test_labeled_deployment_identifier_is_redacted() -> None:
    deployment_id = "-".join(
        ("12345678", "1234", "1234", "1234", "123456789abc")
    )

    findings = scan_text(
        f"Frontend deployment: {deployment_id}".encode(),
        path="evidence.md",
        location="current",
    )
    rendered = render_text("current", findings)

    assert [finding.rule for finding in findings] == ["deployment_identifier"]
    assert deployment_id not in rendered


def test_png_metadata_and_risky_files_are_blocked() -> None:
    png_findings = scan_blob(
        _png_with_text_metadata(),
        path="evidence.png",
        location="current",
    )
    key_findings = scan_blob(b"not a real key", path="server.pem", location="current")

    assert [finding.rule for finding in png_findings] == ["png_metadata"]
    assert [finding.rule for finding in key_findings] == ["risky_tracked_file"]


def test_current_and_history_scopes_use_only_fingerprints(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.name", "Private Author")
    private_email = "author@" + "private.invalid"
    _git(repo, "config", "user.email", private_email)

    historical_host = "old-service." + "up.railway.app"
    tracked = repo / "notes.txt"
    tracked.write_text(f"https://{historical_host}\n", encoding="utf-8")
    _git(repo, "add", "notes.txt")
    _git(repo, "commit", "-m", "add historical value")

    tracked.write_text("safe current content\n", encoding="utf-8")
    _git(repo, "add", "notes.txt")
    _git(repo, "commit", "-m", "clean current value")

    current = audit_current(repo)
    history = audit_history(repo)
    rendered = render_text("history", history)

    assert current == []
    assert {"git_author_email", "git_committer_email", "railway_domain"} <= {
        finding.rule for finding in history
    }
    assert private_email not in rendered
    assert historical_host not in rendered


def test_current_scope_does_not_follow_tracked_symlinks(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    outside = tmp_path / "outside.txt"
    outside.write_text("owner@" + "private.invalid", encoding="utf-8")
    (repo / "outside-link").symlink_to(outside)
    _git(repo, "add", "outside-link")

    findings = audit_current(repo)

    assert [finding.rule for finding in findings] == ["tracked_symlink"]


def test_directory_scope_scans_artifact_without_following_symlinks(
    tmp_path: Path,
) -> None:
    artifact = tmp_path / "artifact"
    artifact.mkdir()
    (artifact / "safe.txt").write_text("owner@example.com", encoding="utf-8")
    private_email = "release@" + "private.invalid"
    (artifact / "unsafe.txt").write_text(private_email, encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("must-not-be-scanned@" + "private.invalid", encoding="utf-8")
    (artifact / "outside-link").symlink_to(outside)

    findings = audit_directory(artifact)
    rendered = render_text("directory", findings)

    assert {finding.rule for finding in findings} == {
        "artifact_symlink",
        "email",
    }
    assert private_email not in rendered
    assert "must-not-be-scanned" not in rendered
