"""Chạy từ apps/chatbot. Tạo cluster PostgreSQL tạm riêng, không dùng URL có sẵn."""

import os
import secrets
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import psycopg
from psycopg import sql


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def run():
    pg = Path(os.environ["CHATBOT_TEST_PG_BIN"]).resolve(strict=True)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("CHATBOT_", "PG", "GEMINI_"))
    }
    env.update(CHATBOT_PROVIDER="ollama_mock", PYTHONUTF8="1")

    def invoke(*args):
        subprocess.run(args, check=True, env=env, timeout=90)

    def python(*args):
        invoke(sys.executable, "-m", *args)

    with tempfile.TemporaryDirectory(prefix="paint-ai-") as tmp:
        data = Path(tmp) / "pgdata"
        pwd = Path(tmp) / "init-password"
        passwords = {
            name: secrets.token_hex(16) for name in ("bootstrap", "chatbot_migrator", "chatbot_app")
        }
        pwd.write_text(passwords["bootstrap"], encoding="ascii")
        invoke(
            pg / "initdb",
            "-D",
            data,
            "--encoding=UTF8",
            "--locale=C",
            "-U",
            "bootstrap",
            "--auth=scram-sha-256",
            "--pwfile",
            pwd,
            "--no-sync",
        )
        port_no = port()
        invoke(
            pg / "pg_ctl",
            "-D",
            data,
            "-w",
            "-l",
            Path(tmp) / "postgres.log",
            "-o",
            f"-h 127.0.0.1 -p {port_no} -c log_statement=none",
            "start",
        )
        try:

            def admin(db):
                return psycopg.connect(
                    host="127.0.0.1",
                    port=port_no,
                    dbname=db,
                    user="bootstrap",
                    password=passwords["bootstrap"],
                    autocommit=True,
                )

            with admin("postgres") as conn:
                for key, role in (("MIGRATION", "chatbot_migrator"), ("DATABASE", "chatbot_app")):
                    conn.execute(
                        sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                            sql.Identifier(role), sql.Literal(passwords[role])
                        )
                    )
                    env[f"CHATBOT_{key}_URL"] = (
                        f"postgresql+psycopg://{role}:{passwords[role]}@127.0.0.1:{port_no}/chatbot_db"
                    )
                conn.execute("CREATE DATABASE chatbot_db OWNER chatbot_migrator")
            with admin("chatbot_db") as conn:
                conn.execute("CREATE EXTENSION vector")
            python("alembic", "upgrade", "head")
            python("alembic", "downgrade", "base")
            python("alembic", "upgrade", "head")
            python("examples.seed_demo")
            env["CHATBOT_ISOLATED"] = "1"
            python(
                "pytest",
                "-q",
                "-s",
                "-p",
                "no:cacheprovider",
                "--tb=short",
                "tests/test_pg_full.py",
            )
        finally:
            invoke(pg / "pg_ctl", "-D", data, "-m", "fast", "-w", "stop")


if __name__ == "__main__":
    run()
