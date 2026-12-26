from functools import lru_cache
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.config import database, redis_url

from app.reads import router
from app.realtime import lifespan, socket
from app.accounts import router as accounts
from app.chat import router as chat
from app.ai.ask import router as ask
from app.push import router as push
from app.news import router as news
from fastapi.exceptions import RequestValidationError

redis_url()
app = FastAPI(title="Krikbuzz Live", lifespan=lifespan)
app.state.engine = database()
app.include_router(router)
app.include_router(accounts)
app.include_router(chat)
app.include_router(ask)
app.include_router(push)
app.include_router(news)
app.websocket("/ws")(socket)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # Do not reflect passwords or other submitted values in validation responses.
    return JSONResponse({"detail":[{"loc":e["loc"],"type":e["type"]} for e in exc.errors()]},
                        status_code=422)


@lru_cache
def services():
    from redis import Redis
    return app.state.engine, Redis.from_url(redis_url(), socket_timeout=1, socket_connect_timeout=1)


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
