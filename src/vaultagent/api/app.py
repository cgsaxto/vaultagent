"""FastAPI application factory for VaultAgent.

We use the factory pattern — `create_app()` builds and returns the app —
rather than a module-level `app = FastAPI()`. Reasons:

  - Tests can build a fresh app with overridden config (Week 2 will use this
    for TestClient with a test database).
  - Configuration is injected at construction time, not read from globals.
  - It mirrors how we build Agents (a factory per conversation): construction
    is explicit, state is not shared by accident.

The module still exposes a module-level `app` at the bottom so the standard
`uvicorn vaultagent.api.app:app` command works.
"""
from __future__ import annotations

import os
from contextlib import asynccontextmanager

import httpx
from anthropic import AsyncAnthropic
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from openai import AsyncOpenAI

from vaultagent.agent.loop import AgentError
from vaultagent.api.errors import agent_error_handler, unhandled_error_handler
from vaultagent.api.routers import chat, health
from vaultagent.config import settings
from vaultagent.db.engine import build_engine, build_sessionmaker
from vaultagent.logging_config import configure_logging
from vaultagent.rag.gemini_client import get_gemini_client
from vaultagent.security.deepseek_scanner import DeepSeekInjectionScanner
from vaultagent.security.output_validator import GeminiOutputVerifier
from vaultagent.security.tool_auditor import ToolAuditor
from vaultagent.tools import build_default_registry

# Bump this on meaningful API changes. Surfaced in the OpenAPI docs.
API_VERSION = "0.1.0"
ANTHROPIC_MAX_RETRIES = 3

_DEFAULT_DEV_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://localhost:3002",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:3001",
    "http://127.0.0.1:3002",
]


def _cors_allowed_origins() -> list[str]:
    """Return explicit CORS origins from the environment or local defaults."""
    raw = os.environ.get("CORS_ALLOWED_ORIGINS", "").strip()
    if not raw:
        return _DEFAULT_DEV_ORIGINS
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager: startup and shutdown logic.

    Startup: build expensive, stateless objects once and store in app.state.
    Shutdown: clean up resources (close connection pools, etc).

    Day 9: AsyncAnthropic client + tool registry.
    Day 10: Postgres async engine + sessionmaker.
    Day 12: will add structlog configuration here.
    """
    # --- startup: build once, reuse across all requests ---

    # 部分 proxy 的 WAF 會擋掉 Anthropic Python SDK
    # 自動附加的 x-stainless-* telemetry headers。
    # 某些 API endpoint 不需要移除這些 headers，且 event_hooks 與 proxy 參數衝突，
    # 所以根據 base_url 決定是否使用 event_hooks。
    base_url = settings.anthropic_base_url
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")

    # 某些 endpoint 需要移除 x-stainless headers 但不需要代理
    if base_url and "needs_strip_headers" in base_url:  # 檢測需要移除 headers 的 endpoint
        async def _strip_stainless(request: httpx.Request) -> None:
            request.headers.raw = [
                (name, value)
                for name, value in request.headers.raw
                if not name.lower().startswith(b"x-stainless")
            ]

        app.state.anthropic_client = AsyncAnthropic(
            api_key=settings.anthropic_api_key.get_secret_value(),
            base_url=base_url,
            max_retries=ANTHROPIC_MAX_RETRIES,
            http_client=httpx.AsyncClient(
                event_hooks={"request": [_strip_stainless]},
            ),
        )
    # 其他 API endpoint 需要代理但不需要移除 headers
    else:
        app.state.anthropic_client = AsyncAnthropic(
            api_key=settings.anthropic_api_key.get_secret_value(),
            base_url=base_url,
            max_retries=ANTHROPIC_MAX_RETRIES,
            http_client=httpx.AsyncClient(
                proxy=proxy,
            ),
        )

    # Database engine + sessionmaker (Day 10)
    app.state.db_engine = build_engine()
    app.state.sessionmaker = build_sessionmaker(app.state.db_engine)

    # Day 32b — L2 ToolAuditor（Gate 2a + 2b）
    # 共用 L1 的 DeepSeek client（同 provider，省連線資源）。
    # gate2a_covered_tools：retrieve 工具在 chunk 層已過 Gate 2a，
    # Gate 2b 對它跳過，避免同一份 RAG 回傳被 DeepSeek 審兩次。
    _deepseek_client = AsyncOpenAI(
        api_key=settings.deepseek_api_key.get_secret_value(),
        base_url=settings.deepseek_base_url,
    )
    _scanner = DeepSeekInjectionScanner(_deepseek_client)
    app.state.auditor = ToolAuditor(
        _scanner,
        gate2a_covered_tools=frozenset({"retrieve"}),
    )

    # Day 60 — L3 GeminiOutputVerifier 接入 /chat 正式路徑。
    # client 用既有單例工廠(embedding 與 L3 共用,Day 35),不另建。
    app.state.verifier = GeminiOutputVerifier(client=get_gemini_client())

    # Tool registry (Day 17+: pass session_maker to enable retrieve tool)
    # Day 32b: pass auditor to enable Gate 2b on all tools;
    #          Gate 2a wires in automatically when session_maker is provided.
    # 無資料庫模式：只註冊不需要 DB 的工具；Gate 2b 仍對 read_file 等生效。
    app.state.registry = build_default_registry(
        session_maker=None,
        auditor=app.state.auditor,
        read_file_root=settings.read_file_allowed_root,
    )
    app.state.model = settings.anthropic_model
    app.state.system_prompt = settings.system_prompt
    app.state.prompt_cache_tools_breakpoint_enabled = (
        settings.prompt_cache_tools_breakpoint_enabled
    )

    yield

    # --- shutdown: close connection pools ---
    await app.state.anthropic_client.close()
    if app.state.db_engine is not None:
        await app.state.db_engine.dispose()


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    # Configure logging first, before any other code runs
    configure_logging(json_logs=settings.json_logs, level=settings.log_level)

    app = FastAPI(
        title="VaultAgent API",
        version=API_VERSION,
        description=(
            "Security-first AI agent platform. "
            "Week 2: web service with /chat endpoint (Day 9)."
        ),
        lifespan=lifespan,
    )

    # CORS middleware (Day 25, env-configurable since Day 92) — explicit
    # origins required because allow_credentials=True forbids a wildcard.
    # Local dev falls back to the localhost list when CORS_ALLOWED_ORIGINS is
    # unset; production sets it to the real frontend origin(s), comma-separated.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_allowed_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register exception handlers (Day 13)
    app.add_exception_handler(AgentError, agent_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)  # 兜底

    # Register routers. Each feature area gets its own router module;
    # main app assembly just wires them together.
    app.include_router(health.router)
    app.include_router(chat.router)

    return app


# Module-level instance for `uvicorn vaultagent.api.app:app`.
app = create_app()
