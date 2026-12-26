"""Consented Web Push subscription endpoints for wicket notifications (Bonus).

Subscription endpoints and keys are never logged. Actual push delivery requires
VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY, and VAPID_SUBJECT in environment variables.
"""
import os
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

router = APIRouter()


class PushKeys(BaseModel):
    model_config = ConfigDict(extra="forbid")
    p256dh: str = Field(min_length=16, max_length=256)
    auth: str = Field(min_length=8, max_length=128)


class PushSubscribeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint: str = Field(min_length=12, max_length=2048)
    keys: PushKeys


class PushUnsubscribeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    endpoint: str = Field(min_length=12, max_length=2048)


def _vapid_public_key() -> str | None:
    pub = os.environ.get("VAPID_PUBLIC_KEY", "").strip()
    priv = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    subj = os.environ.get("VAPID_SUBJECT", "").strip()
    if pub and priv and subj:
        return pub
    return None


def _validate_endpoint(endpoint: str) -> None:
    parsed = urlparse(endpoint)
    if parsed.scheme == "https" and parsed.netloc:
        return
    if parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1"):
        return
    raise HTTPException(422, "Push endpoint must use HTTPS (or loopback HTTP for local testing)")


@router.get("/api/push/config")
def push_config():
    key = _vapid_public_key()
    return {"enabled": bool(key), "publicKey": key}


@router.post("/api/matches/{id}/push/subscribe", status_code=201)
def subscribe(request: Request, id: str, body: PushSubscribeRequest):
    _validate_endpoint(body.endpoint)
    engine = request.app.state.engine
    with engine.begin() as c:
        exists = c.scalar(text("SELECT 1 FROM matches WHERE id=:mid"), dict(mid=id))
        if not exists:
            raise HTTPException(404, "Unknown match")
        current_seq = c.scalar(text("SELECT last_seq FROM matches WHERE id=:mid"), dict(mid=id)) or 0
        c.execute(
            text("""INSERT INTO push_subscriptions(match_id, endpoint, p256dh, auth, last_wicket_seq)
                    VALUES (:mid, :ep, :p256dh, :auth, :seq)
                    ON CONFLICT (endpoint) DO UPDATE
                    SET match_id=EXCLUDED.match_id,
                        p256dh=EXCLUDED.p256dh,
                        auth=EXCLUDED.auth,
                        last_seen_at=now()"""),
            dict(mid=id, ep=body.endpoint, p256dh=body.keys.p256dh, auth=body.keys.auth, seq=current_seq),
        )
    return {"subscribed": True, "matchId": id}


@router.delete("/api/matches/{id}/push/subscribe")
def unsubscribe(request: Request, id: str, body: PushUnsubscribeRequest):
    engine = request.app.state.engine
    with engine.begin() as c:
        c.execute(
            text("DELETE FROM push_subscriptions WHERE match_id=:mid AND endpoint=:ep"),
            dict(mid=id, ep=body.endpoint),
        )
    return {"subscribed": False, "matchId": id}


def claim_wicket_targets(engine, match_id: str, seq: int) -> list[dict]:
    """Atomically advance last_wicket_seq so each wicket is sent at most once per endpoint."""
    with engine.begin() as c:
        rows = c.execute(
            text("""UPDATE push_subscriptions
                    SET last_wicket_seq=:seq, last_seen_at=now()
                    WHERE match_id=:mid AND last_wicket_seq<:seq
                    RETURNING endpoint, p256dh, auth"""),
            dict(mid=match_id, seq=seq),
        ).all()
    return [dict(endpoint=r.endpoint, p256dh=r.p256dh, auth=r.auth) for r in rows]


def remove_expired_endpoint(engine, endpoint: str) -> None:
    with engine.begin() as c:
        c.execute(text("DELETE FROM push_subscriptions WHERE endpoint=:ep"), dict(ep=endpoint))
