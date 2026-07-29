#!/usr/bin/env python3
"""Redacted, offline audit for data that would become public with the repository.

The scanner never emits matched values. Findings contain only a rule name,
repository-relative location, line number when available, and a SHA-256
fingerprint. Gitleaks remains the authoritative secret scanner; this tool
focuses on PII, workstation paths, deployment identifiers, risky tracked file
types, and image metadata.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable, Sequence


_EMAIL = re.compile(
    rb"(?<![A-Za-z0-9._%+-])"
    rb"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
    rb"(?![A-Za-z0-9._%+-])"
)
_HOME_PATH = re.compile(
    rb"(?:/(?:Users|home)/[^/\s]+/|[A-Za-z]:\\Users\\[^\\\s]+\\)",
    re.IGNORECASE,
)
_RAILWAY_DOMAIN = re.compile(
    rb"(?:https?://)?[A-Za-z0-9-]+\.up\.railway\.app",
    re.IGNORECASE,
)
_RAILWAY_INTERNAL = re.compile(
    rb"[A-Za-z0-9-]+\.railway\.internal",
    re.IGNORECASE,
)
_DEPLOYMENT_IDENTIFIER = re.compile(
    rb"(?:project|service|environment|deployment)(?:Id|_id)?"
    rb"[\"'=:\s/]+[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-"
    rb"[0-9a-f]{4}-[0-9a-f]{12}",
    re.IGNORECASE,
)
_PRIVATE_IPV4 = re.compile(
    rb"(?<![0-9])(?:10(?:\.[0-9]{1,3}){3}|192\.168(?:\.[0-9]{1,3}){2}|"
    rb"172\.(?:1[6-9]|2[0-9]|3[01])(?:\.[0-9]{1,3}){2})(?![0-9])"
)
_TEXT_RULES = (
    ("home_path", _HOME_PATH),
    ("railway_domain", _RAILWAY_DOMAIN),
    ("railway_internal_hostname", _RAILWAY_INTERNAL),
    ("deployment_identifier", _DEPLOYMENT_IDENTIFIER),
    ("private_ipv4", _PRIVATE_IPV4),
    ("email", _EMAIL),
)
_SAFE_EMAIL_DOMAINS = {
    "example.com",
    "example.net",
    "example.org",
    "users.noreply.github.com",
}
_SAFE_EMAIL_ADDRESSES = {
    "noreply@github.com",
}
_RISKY_EXACT_NAMES = {".env"}
_RISKY_SUFFIXES = {
    ".bak",
    ".db",
    ".dump",
    ".har",
    ".jks",
    ".key",
    ".keystore",
    ".log",
    ".p12",
    ".pcap",
    ".pem",
    ".pfx",
    ".sqlite",
}
_PNG_METADATA_CHUNKS = {b"eXIf", b"iTXt", b"tEXt", b"tIME", b"zTXt"}
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass(frozen=True)
class Finding:
    rule: str
    path: str
    location: str
    line: int | None
    fingerprint: str


def _run_git(repo: Path, *args: str, input_bytes: bytes | None = None) -> bytes:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git {' '.join(args)} failed: {message}")
    return completed.stdout


def _fingerprint(rule: str, value: bytes) -> str:
    return hashlib.sha256(rule.encode("ascii") + b"\0" + value).hexdigest()[:16]


def _is_safe_email(value: bytes) -> bool:
    try:
        address = value.decode("ascii").lower()
        domain = address.rsplit("@", maxsplit=1)[1]
    except (UnicodeDecodeError, IndexError):
        return False
    return address in _SAFE_EMAIL_ADDRESSES or domain in _SAFE_EMAIL_DOMAINS


def _line_number(data: bytes, offset: int) -> int:
    return data.count(b"\n", 0, offset) + 1


def _looks_like_url_credentials(data: bytes, start: int, end: int) -> bool:
    line_start = data.rfind(b"\n", 0, start) + 1
    line_end = data.find(b"\n", end)
    if line_end < 0:
        line_end = len(data)
    prefix = data[line_start:start]
    suffix = data[end:line_end]
    return b"://" in prefix and re.match(rb":[0-9]+(?:/|$)", suffix) is not None


def _finding(
    *,
    rule: str,
    path: str,
    location: str,
    line: int | None,
    value: bytes,
) -> Finding:
    return Finding(
        rule=rule,
        path=path,
        location=location,
        line=line,
        fingerprint=_fingerprint(rule, value),
    )


def scan_text(data: bytes, *, path: str, location: str) -> list[Finding]:
    """Scan text-like bytes without returning any matched content."""
    if b"\0" in data:
        return []

    findings: list[Finding] = []
    for rule, pattern in _TEXT_RULES:
        for match in pattern.finditer(data):
            value = match.group(0)
            if rule == "email" and _is_safe_email(value):
                continue
            if rule == "email" and _looks_like_url_credentials(
                data,
                match.start(),
                match.end(),
            ):
                continue
            findings.append(
                _finding(
                    rule=rule,
                    path=path,
                    location=location,
                    line=_line_number(data, match.start()),
                    value=value,
                )
            )
    return findings


def scan_png_metadata(data: bytes, *, path: str, location: str) -> list[Finding]:
    if not data.startswith(_PNG_SIGNATURE):
        return []

    findings: list[Finding] = []
    cursor = len(_PNG_SIGNATURE)
    while cursor + 12 <= len(data):
        chunk_size = int.from_bytes(data[cursor : cursor + 4], "big")
        chunk_type = data[cursor + 4 : cursor + 8]
        chunk_end = cursor + 12 + chunk_size
        if chunk_end > len(data):
            findings.append(
                _finding(
                    rule="malformed_png",
                    path=path,
                    location=location,
                    line=None,
                    value=chunk_type,
                )
            )
            break
        if chunk_type in _PNG_METADATA_CHUNKS:
            chunk_data = data[cursor + 8 : cursor + 8 + chunk_size]
            findings.append(
                _finding(
                    rule="png_metadata",
                    path=path,
                    location=location,
                    line=None,
                    value=chunk_type + b"\0" + chunk_data,
                )
            )
        cursor = chunk_end
        if chunk_type == b"IEND":
            break
    return findings


def scan_path(path: str, *, location: str) -> list[Finding]:
    normalized = Path(path)
    lowered_name = normalized.name.lower()
    lowered_suffix = normalized.suffix.lower()
    if lowered_name == ".env.example":
        return []
    if lowered_name in _RISKY_EXACT_NAMES or lowered_suffix in _RISKY_SUFFIXES:
        return [
            _finding(
                rule="risky_tracked_file",
                path=path,
                location=location,
                line=None,
                value=path.encode("utf-8", errors="replace"),
            )
        ]
    return []


def scan_blob(data: bytes, *, path: str, location: str) -> list[Finding]:
    findings = scan_path(path, location=location)
    findings.extend(scan_png_metadata(data, path=path, location=location))
    findings.extend(scan_text(data, path=path, location=location))
    return findings


def _tracked_paths(repo: Path) -> list[str]:
    output = _run_git(repo, "ls-files", "-z")
    return [
        item.decode("utf-8", errors="surrogateescape")
        for item in output.split(b"\0")
        if item
    ]


def audit_current(repo: Path) -> list[Finding]:
    findings: list[Finding] = []
    for relative_path in _tracked_paths(repo):
        file_path = repo / relative_path
        if file_path.is_symlink():
            target = file_path.readlink().as_posix().encode(
                "utf-8",
                errors="surrogateescape",
            )
            findings.append(
                _finding(
                    rule="tracked_symlink",
                    path=relative_path,
                    location="current",
                    line=None,
                    value=target,
                )
            )
            continue
        if not file_path.is_file():
            findings.extend(scan_path(relative_path, location="current"))
            continue
        findings.extend(
            scan_blob(
                file_path.read_bytes(),
                path=relative_path,
                location="current",
            )
        )
    return _deduplicate(findings)


def audit_directory(root: Path) -> list[Finding]:
    """Scan an unpacked release artifact without following symlinks."""
    findings: list[Finding] = []
    for current_dir, directory_names, file_names in os.walk(
        root,
        followlinks=False,
    ):
        current = Path(current_dir)
        for name in sorted(directory_names):
            candidate = current / name
            if not candidate.is_symlink():
                continue
            relative = candidate.relative_to(root).as_posix()
            findings.append(
                _finding(
                    rule="artifact_symlink",
                    path=relative,
                    location="directory",
                    line=None,
                    value=os.readlink(candidate).encode(
                        "utf-8",
                        errors="surrogateescape",
                    ),
                )
            )
            directory_names.remove(name)

        for name in sorted(file_names):
            candidate = current / name
            relative = candidate.relative_to(root).as_posix()
            if candidate.is_symlink():
                findings.append(
                    _finding(
                        rule="artifact_symlink",
                        path=relative,
                        location="directory",
                        line=None,
                        value=os.readlink(candidate).encode(
                            "utf-8",
                            errors="surrogateescape",
                        ),
                    )
                )
                continue
            if not candidate.is_file():
                findings.extend(scan_path(relative, location="directory"))
                continue
            findings.extend(
                scan_blob(
                    candidate.read_bytes(),
                    path=relative,
                    location="directory",
                )
            )
    return _deduplicate(findings)


def _reachable_objects(repo: Path) -> list[tuple[str, str]]:
    output = _run_git(repo, "rev-list", "--objects", "--all")
    objects: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw_line in output.splitlines():
        raw_oid, separator, raw_path = raw_line.partition(b" ")
        oid = raw_oid.decode("ascii")
        if oid in seen:
            continue
        seen.add(oid)
        path = raw_path.decode("utf-8", errors="surrogateescape") if separator else "<object>"
        objects.append((oid, path))
    return objects


def _batch_objects(repo: Path, objects: Sequence[tuple[str, str]]) -> Iterable[tuple[str, str, bytes]]:
    request = b"".join(oid.encode("ascii") + b"\n" for oid, _path in objects)
    response = _run_git(repo, "cat-file", "--batch", input_bytes=request)
    cursor = 0
    for requested_oid, path in objects:
        header_end = response.find(b"\n", cursor)
        if header_end < 0:
            raise RuntimeError("truncated git cat-file batch header")
        header = response[cursor:header_end].split()
        cursor = header_end + 1
        if len(header) == 2 and header[1] == b"missing":
            continue
        if len(header) != 3:
            raise RuntimeError("unexpected git cat-file batch response")
        returned_oid, object_type, raw_size = header
        size = int(raw_size)
        data = response[cursor : cursor + size]
        cursor += size + 1
        if len(data) != size:
            raise RuntimeError("truncated git cat-file batch body")
        if object_type == b"blob":
            yield returned_oid.decode("ascii"), path, data
        elif returned_oid.decode("ascii") != requested_oid:
            raise RuntimeError("git cat-file returned an unexpected object")


def _audit_git_metadata(repo: Path) -> list[Finding]:
    output = _run_git(
        repo,
        "log",
        "--all",
        "--format=%H%x00%ae%x00%ce",
    )
    findings: list[Finding] = []
    for raw_line in output.splitlines():
        parts = raw_line.split(b"\0")
        if len(parts) != 3:
            continue
        commit, author_email, committer_email = parts
        for role, value in (
            ("git_author_email", author_email),
            ("git_committer_email", committer_email),
        ):
            if not value or _is_safe_email(value):
                continue
            findings.append(
                _finding(
                    rule=role,
                    path="<git-metadata>",
                    location=commit.decode("ascii")[:12],
                    line=None,
                    value=value,
                )
            )
    return findings


def audit_history(repo: Path) -> list[Finding]:
    findings = _audit_git_metadata(repo)
    objects = _reachable_objects(repo)
    for oid, path, data in _batch_objects(repo, objects):
        findings.extend(scan_blob(data, path=path, location=oid[:12]))
    return _deduplicate(findings)


def _deduplicate(findings: Iterable[Finding]) -> list[Finding]:
    unique = {
        (finding.rule, finding.path, finding.location, finding.line, finding.fingerprint): finding
        for finding in findings
    }
    return sorted(
        unique.values(),
        key=lambda finding: (
            finding.rule,
            finding.path,
            finding.location,
            finding.line or 0,
            finding.fingerprint,
        ),
    )


def render_text(
    scope: str,
    findings: Sequence[Finding],
    *,
    summary_only: bool = False,
) -> str:
    counts = Counter(finding.rule for finding in findings)
    unique_counts = Counter(
        finding.rule
        for finding in {
            (finding.rule, finding.fingerprint): finding
            for finding in findings
        }.values()
    )
    lines = [
        f"scope={scope}",
        f"status={'CLEAN' if not findings else 'NOT READY'}",
        f"finding_locations={len(findings)}",
        f"unique_fingerprints={sum(unique_counts.values())}",
    ]
    for rule, count in sorted(counts.items()):
        lines.append(f"locations.{rule}={count}")
        lines.append(f"unique.{rule}={unique_counts[rule]}")
    if summary_only:
        return "\n".join(lines) + "\n"
    for finding in findings:
        line = f":{finding.line}" if finding.line is not None else ""
        lines.append(
            f"{finding.rule} {finding.path}{line} "
            f"location={finding.location} fingerprint={finding.fingerprint}"
        )
    return "\n".join(lines) + "\n"


def render_json(scope: str, findings: Sequence[Finding]) -> str:
    payload = {
        "scope": scope,
        "status": "CLEAN" if not findings else "NOT READY",
        "findings": [asdict(finding) for finding in findings],
        "counts": dict(sorted(Counter(finding.rule for finding in findings).items())),
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Audit public-release exposure without printing matched values.",
    )
    parser.add_argument(
        "scope",
        choices=("current", "directory", "history"),
        help=(
            "Scan tracked current files, an unpacked artifact directory, "
            "or all reachable Git history."
        ),
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path.cwd(),
        help="Repository or artifact root (default: current directory).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Redacted output format.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Write redacted output to this path instead of stdout.",
    )
    parser.add_argument(
        "--exit-zero",
        action="store_true",
        help="Report findings without a failing exit status.",
    )
    parser.add_argument(
        "--summary-only",
        action="store_true",
        help="Emit aggregate counts without per-location fingerprints.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    repo = args.repo.resolve()
    if not repo.is_dir():
        print("error: --repo must point to a directory", file=sys.stderr)
        return 2
    if args.scope != "directory" and not (repo / ".git").exists():
        print("error: --repo must point to a Git working tree", file=sys.stderr)
        return 2

    try:
        if args.scope == "current":
            findings = audit_current(repo)
        elif args.scope == "directory":
            findings = audit_directory(repo)
        else:
            findings = audit_history(repo)
    except (OSError, RuntimeError) as error:
        print(f"error: release audit failed: {error}", file=sys.stderr)
        return 2

    rendered = (
        render_json(args.scope, findings)
        if args.format == "json"
        else render_text(args.scope, findings, summary_only=args.summary_only)
    )
    if args.output is not None:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    if findings and not args.exit_zero:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
