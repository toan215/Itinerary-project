"""Database session and engine configuration."""

from collections.abc import AsyncGenerator
from uuid import uuid4

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings


def engine_options(database_url: str) -> dict:
    """Connection settings that suit the address the app was given."""
    if make_url(database_url).port != 6543:
        return {"pool_pre_ping": True}
    # Supabase's transaction pooler, for serverless: each transaction may get another
    # server connection, so prepared statements must not be cached or reuse a name.
    return {
        "poolclass": NullPool,
        "connect_args": {
            "statement_cache_size": 0,
            "prepared_statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
        },
    }


# Create async engine
engine = create_async_engine(
    settings.database_url,
    echo=False,  # Disable SQL logging (embedding vectors are too verbose)
    **engine_options(settings.database_url),
)

# Session factory
async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Dependency for getting database session."""
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()
