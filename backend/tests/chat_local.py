"""Offline integration suite with real PostgreSQL, HTTP, WS, simulator and browser.
Only synthetic accounts in a new temporary database. No provider credentials required.
"""
import os
from pathlib import Path
import secrets
import subprocess
from threading import Event, Thread
import time
from unittest.mock import patch
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import text
import uvicorn

from app.config import database
from app.simulator import run
from app.store import seed
from tests.phase4 import check, model, TestQuota
from tests.test_moderation import service


def exercise():
    engine=database()
    command.upgrade(Config("alembic.ini"), "head")
    seed(engine)
    check(engine,offline=True)
    from app.main import app
    root=Path(__file__).resolve().parents[2]
    stop=Event()
    server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=8517,log_level="warning"))
    api=Thread(target=server.run,daemon=True)
    worker=Thread(target=run,args=(engine,stop,2.5),daemon=True)
    # Only the browser fixture needs account creation in this isolated suite.
    with patch("app.realtime.configured",side_effect=lambda:service(model)), \
         patch("app.chat.consume",new=TestQuota()), patch("app.identity.passwords") as hasher:
        hasher.return_value.hash.return_value=secrets.token_hex(40)
        worker.start()
        api.start()
        try:
            for _ in range(300):
                if server.started:
                    break
                time.sleep(.1)
            assert server.started
            subprocess.run(["node","browser-check.cjs"],cwd=root/"frontend",check=True,
                env=dict(os.environ,KRIK_CHAT_TEST="1",NEXT_TELEMETRY_DISABLED="1"),timeout=120)
            subprocess.run(["node","load-tests/baseline.mjs","http://127.0.0.1:8517"],
                           cwd=root,check=True,timeout=150)
        finally:
            server.should_exit=True
            stop.set()
            api.join(6)
            worker.join(6)
            engine.dispose()


if __name__ == "__main__":
    parent=database()
    if parent.url.host not in {"localhost","127.0.0.1"} or not parent.url.database.endswith("_test"):
        raise RuntimeError("Requires an isolated local _test database")
    name="chat_"+uuid4().hex+"_test"
    with parent.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
        try:
            env=dict(os.environ,DATABASE_URL=parent.url.set(database=name).render_as_string(hide_password=False),
                     ADMIN_EMAIL="",ADMIN_PASSWORD="",LLM_API_KEY="",PUBLIC_ORIGIN="http://127.0.0.1:3117",
                     JWT_SECRET=secrets.token_hex(32))
            subprocess.run([os.sys.executable,"-u","-c","from tests.chat_local import exercise; exercise()"],
                           env=env,check=True)
        finally:
            c.execute(text(f'DROP DATABASE "{name}"'))
