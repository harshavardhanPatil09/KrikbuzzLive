import logging
import signal
import time
from threading import Event
from sqlalchemy import text
from app.config import database, interval
from app.store import deliver


def run(engine, stop, period):
    # Session lock and all deliveries share one physical connection.
    with engine.connect() as c:
        with c.begin():
            if not c.scalar(text("SELECT pg_try_advisory_lock(92002)")):
                raise RuntimeError("A simulator already owns demo")
        deadline = time.monotonic()
        try:
            while not stop.wait(max(0, deadline-time.monotonic())):
                with c.begin():
                    event = deliver(c)
                logging.info("Committed demo seq=%d", event["seq"])
                deadline += period
                if deadline < time.monotonic():
                    deadline = time.monotonic() + period
        finally:
            if not c.invalidated:
                c.execute(text("SELECT pg_advisory_unlock(92002)"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    stop = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    run(database(), stop, interval())
