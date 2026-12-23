import os
from urllib.parse import urlsplit
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url


def database_url():
    url = make_url(os.environ["DATABASE_URL"])
    if url.drivername != "postgresql+psycopg" or not url.database:
        raise ValueError("DATABASE_URL must specify a PostgreSQL database via psycopg")
    return url


def redis_url():
    url = os.environ["REDIS_URL"]
    parsed = urlsplit(url)
    if parsed.scheme not in ("redis", "rediss") or not parsed.hostname:
        raise ValueError("REDIS_URL must specify a Redis host")
    return url


def database():
    return create_engine(database_url(), pool_pre_ping=True, connect_args={"connect_timeout": 3})


def interval():
    seconds = float(os.getenv("BALL_INTERVAL_SECONDS", "2.5"))
    if not 0 < seconds < 3:
        raise ValueError("BALL_INTERVAL_SECONDS must be positive and below 3")
    return seconds
