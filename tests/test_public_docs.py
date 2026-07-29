"""Offline contracts for public documentation and safe configuration examples."""

from __future__ import annotations

import re
import stat
import tomllib
from collections import Counter
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_MARKDOWN = (
    ROOT / "README.md",
    ROOT / "SECURITY.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "docs" / "THREAT_MODEL.md",
    ROOT / "docs" / "DEPLOYMENT.md",
    ROOT / "docs" / "DEMO.md",
) + tuple(sorted((ROOT / "docs" / "evidence").glob("*/README.md")))
MARKDOWN_LINK = re.compile(r"!?\[[^\]]*]\(([^)]+)\)")
KEY_SHAPES = (
    re.compile(r"sk-ant-[A-Za-z0-9_-]+"),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY"),
)


def _local_link_targets(document: Path) -> list[Path]:
    targets: list[Path] = []
    for raw_target in MARKDOWN_LINK.findall(document.read_text(encoding="utf-8")):
        target = raw_target.strip("<>").split("#", maxsplit=1)[0]
        if not target or target.startswith(("http://", "https://", "mailto:")):
            continue
        assert not target.startswith("/"), f"{document}: local link must be relative: {target}"
        targets.append((document.parent / target).resolve())
    return targets


@pytest.mark.parametrize("document", PUBLIC_MARKDOWN)
def test_public_markdown_local_links_exist(document: Path) -> None:
    assert document.is_file()
    for target in _local_link_targets(document):
        assert target.is_file(), f"{document}: missing local link target {target}"


def test_env_example_is_inert_and_complete() -> None:
    content = (ROOT / ".env.example").read_text(encoding="utf-8")
    parsed_entries = [
        line.split("=", maxsplit=1)
        for line in content.splitlines()
        if line and not line.startswith("#")
    ]
    entries = dict(parsed_entries)
    counts = Counter(key for key, _value in parsed_entries)

    required = {
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "DEEPSEEK_API_KEY",
        "DEEPSEEK_BASE_URL",
        "POSTGRES_PASSWORD",
        "DATABASE_URL",
        "READ_FILE_ALLOWED_ROOT",
        "CORS_ALLOWED_ORIGINS",
        "LANGFUSE_ENABLED",
        "NEXT_PUBLIC_API_BASE",
    }
    assert required <= entries.keys()
    assert all(counts[key] == 1 for key in required)
    assert entries["ANTHROPIC_API_KEY"] == "replace-me"
    assert entries["GEMINI_API_KEY"] == "replace-me"
    assert entries["DEEPSEEK_API_KEY"] == "replace-me"
    assert entries["POSTGRES_PASSWORD"].startswith("replace-me")
    assert "replace-me" in entries["DATABASE_URL"]
    assert entries["LANGFUSE_ENABLED"] == "false"
    assert entries["LANGFUSE_PUBLIC_KEY"] == ""
    assert entries["LANGFUSE_SECRET_KEY"] == ""
    assert entries["READ_FILE_ALLOWED_ROOT"] == "data"
    assert all(not pattern.search(content) for pattern in KEY_SHAPES)


def test_offline_demo_contract_is_safe() -> None:
    script = ROOT / "scripts" / "run_offline_demo.sh"
    content = script.read_text(encoding="utf-8")

    assert script.stat().st_mode & stat.S_IXUSR
    assert '"$repo_root"/.env*' in content
    assert '"$repo_root"/frontend/.env*' in content
    assert "LANGFUSE_ENABLED=false" in content
    assert "offline-demo-placeholder" in content
    assert "test_full_pipeline_demo.py" in content
    assert "lib/api.test.ts" in content
    assert "hooks/useStreamingChat.test.ts" in content
    assert "app/page.test.tsx" in content

    demo = (ROOT / "docs" / "DEMO.md").read_text(encoding="utf-8")
    assert "railway.app" not in demo
    assert "up.railway.app" not in demo
    assert "L1 remains" in demo and "shadow-only" in demo


def test_default_python_suite_excludes_live_integrations() -> None:
    with (ROOT / "pyproject.toml").open("rb") as config_file:
        config = tomllib.load(config_file)

    addopts = config["tool"]["pytest"]["ini_options"]["addopts"]
    assert "not integration" in addopts
