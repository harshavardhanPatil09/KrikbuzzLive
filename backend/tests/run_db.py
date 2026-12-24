"""Create a uniquely named scratch DB on a local development Postgres server."""
import os
import subprocess
import sys
from uuid import uuid4
from sqlalchemy import text
from app.config import database

engine = database()
if engine.url.host not in {"postgres", "localhost", "127.0.0.1"}:
    raise RuntimeError("Only run this on a local development server")
name = "krik_" + uuid4().hex + "_test"
with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
    c.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        url = engine.url.set(database=name).render_as_string(hide_password=False)
        env = dict(os.environ, DATABASE_URL=url, ADMIN_EMAIL="", ADMIN_PASSWORD="")
        suite = "tests.phase4" if os.getenv("KRIK_CHAT_SUITE") == "1" else "tests.integration"
        if os.getenv('KRIK_PHASE5') == '1':
            suite = 'tests.phase5'
        subprocess.run([sys.executable, "-m", suite], check=True, env=env)
    finally:
        c.execute(text(f'DROP DATABASE "{name}"'))
