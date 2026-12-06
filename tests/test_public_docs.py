"""Offline contracts for public documentation and safe configuration examples."""

from __future__ import annotations

import json
import re
import stat
import tomllib
from collections import Counter
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
PUBLIC_MARKDOWN = (
    ROOT / "README.md",
    ROOT / "README.zh-CN.md",
    ROOT / "SECURITY.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "docs" / "THREAT_MODEL.md",
    ROOT / "docs" / "DEPLOYMENT.md",
    ROOT / "docs" / "DEMO.md",
    ROOT / "docs" / "RELEASE.md",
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


def test_release_metadata_is_consistent_and_source_only() -> None:
    with (ROOT / "pyproject.toml").open("rb") as config_file:
        python_config = tomllib.load(config_file)
    python_project = python_config["project"]
    frontend_package = json.loads(
        (ROOT / "frontend" / "package.json").read_text(encoding="utf-8")
    )
    frontend_lock = json.loads(
        (ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8")
    )

    expected_version = "0.1.0"
    assert python_project["version"] == expected_version
    assert frontend_package["version"] == expected_version
    assert frontend_lock["version"] == expected_version
    assert frontend_lock["packages"][""]["version"] == expected_version
    assert frontend_package["private"] is True
    python_constraints = python_config["tool"]["uv"]["constraint-dependencies"]
    assert "anyio>=4.14.2" in python_constraints
    assert "certifi>=2026.10.18" in python_constraints
    assert "cryptography>=50.0.0" in python_constraints
    assert "pyasn1>=0.6.5" in python_constraints
    assert "urllib3>=2.8.0" in python_constraints
    assert frontend_package["devDependencies"]["postcss"] == "8.5.26"
    assert frontend_package["overrides"]["brace-expansion"] == "5.1.2"
    assert frontend_package["overrides"]["nanoid"] == "3.3.18"
    assert frontend_package["overrides"]["next"]["postcss"] == "8.5.26"
    assert frontend_package["overrides"]["next"]["sharp"] == "0.35.6"
    assert frontend_lock["packages"]["node_modules/brace-expansion"][
        "version"
    ] == "5.1.2"
    assert frontend_lock["packages"]["node_modules/nanoid"]["version"] == "3.3.18"
    assert frontend_lock["packages"]["node_modules/postcss"]["version"] == "8.5.26"
    assert frontend_lock["packages"]["node_modules/sharp"]["version"] == "0.35.6"
    assert python_project["license"] == "Apache-2.0"
    assert (ROOT / "LICENSE").is_file()
    assert (ROOT / "SECURITY.md").is_file()
    assert (ROOT / "CHANGELOG.md").is_file()
    assert (ROOT / "docs" / "PROVENANCE.md").is_file()

    release = (ROOT / "docs" / "RELEASE.md").read_text(encoding="utf-8")
    normalized_release = " ".join(release.split())
    assert "does **not** publish to PyPI or npm" in normalized_release
    assert "does not publish a prebuilt container image" in normalized_release
    assert "does not publish or link" in normalized_release
    assert "Railway" in normalized_release
    assert "L1 remains shadow-only" in normalized_release
    assert "## Rollback" in release


def test_public_release_status_is_current() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    security = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    normalized_security = " ".join(security.split())
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    release = (ROOT / "docs" / "RELEASE.md").read_text(encoding="utf-8")

    assert "`v0.1.0` is the initial public, source-only release" in readme
    assert "has not been published" not in readme
    assert "canonical source repository is public" in readme
    assert "private vulnerability reporting" in normalized_security
    assert "At the public launch" not in security
    assert "Before the first public release" not in security
    assert "## [0.1.0] - 2026-08-09" in changelog
    assert "## [Unreleased]" in changelog
    assert "Vercel frontend, Render Docker backend, and Neon PostgreSQL 17" in changelog
    assert "frontend Node 24 engine range" in changelog
    assert "public, source-only `v0.1.0`" in release


def test_bilingual_readme_contract_is_reciprocal_and_security_consistent() -> None:
    english = (ROOT / "README.md").read_text(encoding="utf-8")
    simplified_chinese = (ROOT / "README.zh-CN.md").read_text(encoding="utf-8")

    assert "[简体中文](README.zh-CN.md)" in english
    assert "[English](README.md)" in simplified_chinese
    assert "`v0.1.0` 是首个公开发布的纯源码版本" in simplified_chinese
    assert "L1 仍仅以影子模式运行" in simplified_chinese
    assert "不得将其描述为正在保护实时流量" in simplified_chinese
    assert "不依赖这些服务商" in simplified_chinese
    assert "繁體中文" not in simplified_chinese


def test_github_public_interaction_templates_fail_safe() -> None:
    issue_root = ROOT / ".github" / "ISSUE_TEMPLATE"
    bug = (issue_root / "bug_report.yml").read_text(encoding="utf-8")
    feature = (issue_root / "feature_request.yml").read_text(encoding="utf-8")
    chooser = (issue_root / "config.yml").read_text(encoding="utf-8")
    pull_request = (
        ROOT / ".github" / "pull_request_template.md"
    ).read_text(encoding="utf-8")

    assert "not a suspected security vulnerability" in bug
    assert "synthetic or redacted data" in bug
    assert "does not disclose a suspected vulnerability" in feature
    assert "not propose manufactured traffic" in feature
    assert "blank_issues_enabled: false" in chooser
    assert "/security/advisories/new" in chooser
    assert "included no secrets" in pull_request
    assert "did not manufacture traffic" in pull_request
