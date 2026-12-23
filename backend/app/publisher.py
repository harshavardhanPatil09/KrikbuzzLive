"""One ordered outbox publisher. Redis is a notification channel, never a cursor."""
import json
import logging
import time

from sqlalchemy import text
from app.config import database, redis_url


def publish_next(engine, cache):
    with engine.begin() as c:
        if not c.scalar(text("SELECT pg_try_advisory_xact_lock(92003)")):
            return False
        row = c.execute(text("""SELECT id,payload FROM outbox_events
            WHERE published_at IS NULL ORDER BY id LIMIT 1 FOR UPDATE""")).first()
        if not row:
            return False
        cache.publish("krik.events", json.dumps(row.payload))
        c.execute(text("UPDATE outbox_events SET published_at=clock_timestamp() WHERE id=:id"),
                  dict(id=row.id))
        return True


def main():
    from redis import Redis
    engine = database()
    cache = Redis.from_url(redis_url(), socket_timeout=1, socket_connect_timeout=1)
    delay = 0.1
    while True:
        try:
            if not publish_next(engine, cache):
                time.sleep(0.04)
            delay = 0.1
        except Exception as exc:
            logging.warning("Outbox retry after %s", type(exc).__name__)
            time.sleep(delay)
            delay = min(3, delay*2)


if __name__ == "__main__":
    main()
