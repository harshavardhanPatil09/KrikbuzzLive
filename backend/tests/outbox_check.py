"""Simulate acknowledgement loss with a test-only transport and a real test database."""
import json
from sqlalchemy import text
from app.publisher import publish_next
from app.store import deliver


def check_outbox(engine):
    assert engine.url.database.endswith("_test")
    with engine.begin() as c:
        for _ in range(2):
            deliver(c, "1")
        expected = c.scalars(text("""SELECT ball_seq FROM outbox_events
            WHERE published_at IS NULL ORDER BY id LIMIT 2""")).all()
    seen = []

    class Transport:
        def publish(self, channel, payload):
            assert channel == "krik.events"
            seen.append(json.loads(payload)["seq"])
            if len(seen) == 1:
                raise TimeoutError("Lost acknowledgement")

    cache = Transport()
    try:
        publish_next(engine, cache)
    except TimeoutError:
        pass
    assert publish_next(engine, cache)
    assert publish_next(engine, cache)
    assert seen == [expected[0], *expected]
    print("Outbox retry order passed", seen)
