from contextlib import asynccontextmanager

from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

from ..config import Settings
from .store import AiStore


def checked_url(value: str):
    url = make_url(value)
    if url.database != "chatbot_db" or url.drivername not in ("postgresql", "postgresql+psycopg"):
        raise ValueError("Use PostgreSQL database chatbot_db")
    return url.set(drivername="postgresql+psycopg")


@asynccontextmanager
async def database(settings: Settings):
    if not settings.database_url:
        raise ValueError("Missing CHATBOT_DATABASE_URL")
    engine = create_async_engine(
        checked_url(settings.database_url.get_secret_value()),
        pool_size=settings.pool_size,
        max_overflow=0,
        pool_timeout=1,
        hide_parameters=True,
        connect_args={"connect_timeout": 2, "options": "-c statement_timeout=2000"},
    )
    try:
        async with engine.connect() as conn:
            ok = await conn.scalar(
                text("""
                SELECT current_database()='chatbot_db' AND current_user='chatbot_app'
                    AND NOT has_schema_privilege(current_user,'chatbot_ai','CREATE')
                    AND NOT has_table_privilege(current_user,'chatbot_ai.rag_chunk','INSERT')
                    AND EXISTS (SELECT 1 FROM chatbot_ai.alembic_version WHERE version_num='0001_full')
                    AND EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid='chatbot_ai.rag_chunk'::regclass
                                AND attname='embedding' AND atttypmod=1536)
            """)
            )
            if not ok:
                raise RuntimeError("Check chatbot_db role, migration and vector dimension")
        yield AiStore(engine)
    finally:
        await engine.dispose()
