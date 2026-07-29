from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from vaultagent.config import settings


def build_engine() -> AsyncEngine:
    """Create the async engine. A factory (not a module global) so tests and
    Alembic can build their own engine instead of importing a shared one.
    """
    return create_async_engine(
        settings.database_url,
        echo=settings.db_echo,
        pool_pre_ping=True,   # 連線在被用之前先 ping，自動丟棄死連線
    )


def build_sessionmaker(
    engine: AsyncEngine,
) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
