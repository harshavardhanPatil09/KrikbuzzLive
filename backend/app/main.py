from functools import lru_cache
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.config import database, database_url, redis_url

database_url()
redis_url()
app = FastAPI(title="Krikbuzz Live")


@lru_cache
def services():
    from redis import Redis
    return database(), Redis.from_url(redis_url(), socket_timeout=1, socket_connect_timeout=1)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/ready")
def ready():
    try:
        engine, cache = services()
        with engine.connect() as c:
            fresh = c.scalar(text("""SELECT last_seq > 0 AND updated_at >=
                clock_timestamp() - interval '3 seconds' FROM matches WHERE id='demo'"""))
        if fresh:
            from redis.exceptions import RedisError
            try:
                if cache.ping():
                    return {"status": "ready"}
            except RedisError:
                pass
    except (SQLAlchemyError, ImportError):
        pass
    return JSONResponse({"status": "unavailable"}, status_code=503)
