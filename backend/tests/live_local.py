"""Local single-instance integration suite. Never use a live database."""
import os
from pathlib import Path
import subprocess
import time
from threading import Event, Thread
import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from app.config import database
from app.simulator import run
from app.store import deliver, seed

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = "http://127.0.0.1:8517"


def main():
    engine = database()
    if not engine.url.database.endswith("_test") or engine.url.host not in {"127.0.0.1","localhost"}:
        raise RuntimeError("Use a dedicated local test database")
    command.upgrade(Config("alembic.ini"), "head")
    seed(engine)
    from tests.outbox_check import check_outbox
    check_outbox(engine)
    os.environ["PUBLIC_ORIGIN"] = "http://127.0.0.1:3117"
    # Cross the 256-row page boundary with deterministic legal deliveries.
    with engine.begin() as c:
        existing = c.scalar(text("SELECT last_seq FROM matches WHERE id='demo'"))
        for _ in range(existing, 260):
            deliver(c, "0")
    from app.main import app
    stop = Event()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8517, log_level="warning"))
    api = Thread(target=server.run, daemon=True)
    worker = Thread(target=run, args=(engine, stop, 2.5), daemon=True)
    worker.start()
    api.start()
    try:
        for _ in range(300):
            if server.started and worker.is_alive():
                with engine.connect() as c:
                    if c.scalar(text("SELECT last_seq FROM matches WHERE id='demo'")):
                        break
            time.sleep(.1)
        else:
            raise RuntimeError("API or simulator unavailable")
        for script in ("contract", "baseline"):
            print("Running", script, flush=True)
            subprocess.run(["node", f"load-tests/{script}.mjs", ORIGIN],
                           cwd=ROOT, check=True, timeout=150)
        if os.getenv("KRIK_TEST_SUITE"):
            subprocess.run(["node", "browser-check.cjs"], cwd=ROOT/"frontend",
                           check=True, timeout=100)
    finally:
        stop.set()
        server.should_exit = True
        api.join(8)
        worker.join(5)
        engine.dispose()


if __name__ == "__main__":
    main()
