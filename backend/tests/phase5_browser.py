"""Local browser exercise against the same isolated backend as the API tests."""
import asyncio
import os
from pathlib import Path
import subprocess
from threading import Event, Thread
import time
from unittest.mock import patch

import uvicorn

from app.ai.commentary import run
from app.main import app
from app.simulator import run as simulate
from tests.phase5 import model
from tests.test_moderation import service


def check_browser(engine):
    root = Path(__file__).resolve().parents[2]
    stop = Event()
    server = uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=8517,log_level="warning"))

    async def worker():
        provider = service(model)
        try:
            await run(engine,provider,stop)
        finally:
            await provider.close()

    threads = [Thread(target=server.run), Thread(target=simulate,args=(engine,stop,2.5)),
               Thread(target=lambda:asyncio.run(worker()))]
    with patch("app.realtime.configured",side_effect=lambda:service(model)):
        for thread in threads:
            thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(.1)
            assert server.started
            subprocess.run(["node","browser-check.cjs"],cwd=root/"frontend",check=True,
                env=dict(os.environ,KRIK_ASK_TEST="1",NEXT_TELEMETRY_DISABLED="1"),timeout=240 if os.getenv("KRIK_PHASE6") else 110)
            if os.getenv("KRIK_LOAD")=="1":
                subprocess.run(["node","load-tests/baseline.mjs","http://127.0.0.1:8517"],
                               cwd=root,check=True,timeout=150)
        finally:
            server.should_exit=True
            stop.set()
            for thread in threads:
                thread.join(8)
