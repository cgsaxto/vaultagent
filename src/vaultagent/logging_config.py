# src/vaultagent/logging_config.py
import logging
import structlog


def configure_logging(json_logs: bool = True, level: str = "INFO") -> None:
    """全 app 共用的 structlog 設定。app 啟動時呼叫一次。"""
    shared_processors: list = [
        # 把 contextvars 綁的東西（conversation_id / request_id）merge 進每一筆 log
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]

    if json_logs:
        renderer = structlog.processors.JSONRenderer()
    else:
        # 本機開發看得舒服一點（彩色、人類可讀）
        renderer = structlog.dev.ConsoleRenderer()

    structlog.configure(
        processors=shared_processors + [renderer],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelName(level)
        ),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
