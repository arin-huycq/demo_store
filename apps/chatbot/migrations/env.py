"""Alembic chạy riêng bằng tài khoản migration. Server không có quyền DDL."""

import os

from alembic import context
from demo_store_chatbot.database.connection import checked_url
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

engine = create_engine(
    checked_url(os.environ["CHATBOT_MIGRATION_URL"]), poolclass=NullPool
)
with engine.begin() as connection:
    if connection.scalar(text("select current_database()")) != "chatbot_db":
        raise RuntimeError("Expected isolated chatbot_db")
    connection.execute(text("CREATE SCHEMA IF NOT EXISTS chatbot_ai"))
    context.configure(connection=connection, version_table_schema="chatbot_ai")
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
