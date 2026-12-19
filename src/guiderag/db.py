"""Postgres connection pool."""

from psycopg_pool import AsyncConnectionPool

from guiderag.config import Settings


def create_pool(settings: Settings) -> AsyncConnectionPool:
    """Build a pool that is opened explicitly by the app lifespan."""
    return AsyncConnectionPool(
        conninfo=str(settings.database_url),
        min_size=settings.db_pool_min_size,
        max_size=settings.db_pool_max_size,
        open=False,
        kwargs={"autocommit": True},
    )


async def ping(pool: AsyncConnectionPool) -> bool:
    """Return True if the database answers a trivial query."""
    try:
        async with pool.connection(timeout=2) as conn:
            await conn.execute("SELECT 1")
    except Exception:
        return False
    return True
