"""Tests for centralized environment-backed application settings."""

from pathlib import Path

from vaultagent.config import Settings


_REQUIRED_SETTINGS = {
    "anthropic_api_key": "test-anthropic-key",
    "gemini_api_key": "test-gemini-key",
    "deepseek_api_key": "test-deepseek-key",
    "database_url": "postgresql+asyncpg://user:pass@localhost/test",
}


def test_prompt_cache_tools_breakpoint_defaults_to_enabled(monkeypatch):
    monkeypatch.delenv("PROMPT_CACHE_TOOLS_BREAKPOINT_ENABLED", raising=False)

    configured = Settings(_env_file=None, **_REQUIRED_SETTINGS)

    assert configured.prompt_cache_tools_breakpoint_enabled is True


def test_prompt_cache_tools_breakpoint_can_be_disabled_by_environment(monkeypatch):
    monkeypatch.setenv("PROMPT_CACHE_TOOLS_BREAKPOINT_ENABLED", "false")

    configured = Settings(_env_file=None, **_REQUIRED_SETTINGS)

    assert configured.prompt_cache_tools_breakpoint_enabled is False


def test_langfuse_defaults_to_enabled(monkeypatch):
    monkeypatch.delenv("LANGFUSE_ENABLED", raising=False)

    configured = Settings(_env_file=None, **_REQUIRED_SETTINGS)

    assert configured.langfuse_enabled is True


def test_langfuse_can_be_disabled_for_offline_processes(monkeypatch):
    monkeypatch.setenv("LANGFUSE_ENABLED", "false")

    configured = Settings(_env_file=None, **_REQUIRED_SETTINGS)

    assert configured.langfuse_enabled is False


def test_database_echo_defaults_to_disabled(monkeypatch):
    monkeypatch.delenv("DB_ECHO", raising=False)

    configured = Settings(_env_file=None, **_REQUIRED_SETTINGS)

    assert configured.db_echo is False


def test_database_echo_can_be_enabled_for_explicit_local_debugging(monkeypatch):
    monkeypatch.setenv("DB_ECHO", "true")

    configured = Settings(_env_file=None, **_REQUIRED_SETTINGS)

    assert configured.db_echo is True


def test_read_file_root_defaults_to_portable_relative_path(monkeypatch):
    monkeypatch.delenv("READ_FILE_ALLOWED_ROOT", raising=False)

    configured = Settings(_env_file=None, **_REQUIRED_SETTINGS)

    assert configured.read_file_allowed_root == Path("data")


def test_read_file_root_can_be_set_by_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("READ_FILE_ALLOWED_ROOT", str(tmp_path))

    configured = Settings(_env_file=None, **_REQUIRED_SETTINGS)

    assert configured.read_file_allowed_root == tmp_path
