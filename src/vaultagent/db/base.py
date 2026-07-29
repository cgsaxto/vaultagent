import uuid

from sqlalchemy import event
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


# SQLAlchemy 2.0 的 `default=` 在 flush 時才執行，不是 construct 時。
# `init` event 在 __init__ 設定 kwargs 之前觸發，透過 kwargs.setdefault 注入 id，
# 讓 construct 後立即有 UUID（structlog bind、blocked response 等使用）。
@event.listens_for(Base, "init", propagate=True)
def _assign_uuid_on_init(target, args, kwargs):
    if "id" not in kwargs:
        kwargs["id"] = uuid.uuid4()
