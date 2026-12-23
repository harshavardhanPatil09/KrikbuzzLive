"""Approved chat only. AI runs outside both database transactions."""
import asyncio
import secrets
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.ai.moderation import Rejected, approve, normalize
from app.ai.provider import Unavailable
from app.config import redis_url
from app.identity import current

router = APIRouter(prefix="/api/matches")
MAX_ID = 2**63-1
LIMIT = """
local t = redis.call('TIME')
local now = tonumber(t[1])*1000000 + tonumber(t[2])
local k = KEYS[1]
redis.call('ZREMRANGEBYSCORE', k, '-inf', now-10000000)
if redis.call('ZCARD', k) >= 5 then
  local oldest = redis.call('ZRANGE', k, 0, 0, 'WITHSCORES')
  return math.max(1, math.ceil((tonumber(oldest[2])+10000000-now)/1000000))
end
redis.call('ZADD', k, now, ARGV[1])
redis.call('PEXPIRE', k, 10000)
return 0
"""


class ChatBody(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1,max_length=300)


@lru_cache
def limiter():
    from redis import Redis
    return Redis.from_url(redis_url(), socket_connect_timeout=1, socket_timeout=1)


def consume(uid):
    try:
        from redis.exceptions import RedisError
    except ImportError:
        raise Unavailable() from None
    try:
        return limiter().eval(LIMIT,1,f"krik:chat:user:{uid}",secrets.token_hex(16))
    except RedisError:
        raise Unavailable() from None


def check_match(c, mid):
    if not c.scalar(text("SELECT 1 FROM matches WHERE id=:mid"),dict(mid=mid)):
        raise HTTPException(404,"Unknown match")


def attempt(id: str, request: Request, user=Depends(current)):
    try:
        with request.app.state.engine.connect() as c:
            check_match(c,id)
        wait = consume(user.id)
    except (Unavailable, SQLAlchemyError):
        raise HTTPException(503,"Chat is temporarily unavailable") from None
    if wait:
        raise HTTPException(429,"Chat limit reached",headers={"Retry-After":str(wait)})
    return user


def public(row):
    return dict(id=str(row.id),matchId=row.match_id,userId=str(row.user_id),
                name=row.display_name,text=row.body,createdAt=row.created_at.isoformat())


def persist(engine, mid, user, body, provider, model):
    with engine.begin() as c:
        # Serialize just this match's chat commits, independently of the score cursor.
        number = c.scalar(text("""INSERT INTO chat_heads AS h VALUES (:mid,1)
            ON CONFLICT(match_id) DO UPDATE SET last_id=h.last_id+1 RETURNING last_id"""),
            dict(mid=mid))
        row = c.execute(text("""INSERT INTO chat_messages
            (match_id,id,user_id,display_name,body,moderation_status,provider,model)
            VALUES (:mid,:n,:uid,:name,:body,'approved',:provider,:model) RETURNING *"""),
            dict(mid=mid,n=number,uid=user.id,name=user.name,body=body,
                 provider=provider,model=model)).one()
        message = public(row)
        payload = Jsonb(dict(type="chat",matchId=mid,message=message))
        c.execute(text("""INSERT INTO outbox_events(match_id,event_type,payload)
                          VALUES (:mid,'chat',:payload)"""),dict(mid=mid,payload=payload))
    return message


def head(engine, mid):
    with engine.connect() as c:
        return c.scalar(text("SELECT last_id FROM chat_heads WHERE match_id=:mid"),dict(mid=mid)) or 0


def rows(engine, mid, limit, before=None, after=None):
    with engine.connect() as c:
        check_match(c,mid)
        clause = "AND id>:cursor ORDER BY id" if after is not None else (
            "AND id<:cursor ORDER BY id DESC" if before else "ORDER BY id DESC")
        result = c.execute(text("SELECT * FROM chat_messages WHERE match_id=:mid "
            "AND moderation_status='approved' "+clause+" LIMIT :size"),
            dict(mid=mid,cursor=after if after is not None else before,size=limit))
        batch = [public(row) for row in result]
        return batch if after is not None else batch[::-1]


@router.get("/{id}/chat")
def history(request: Request, id: str, limit: int = Query(50, ge=1, le=100),
            before: int | None = Query(None,gt=0,le=MAX_ID),
            after: int | None = Query(None,ge=0,le=MAX_ID)):
    if before is not None and after is not None:
        raise HTTPException(400,"Choose before or after")
    batch = rows(request.app.state.engine,id,limit+1,before,after)
    messages = batch[:limit] if after is not None else batch[-limit:]
    return dict(messages=messages,hasMore=len(batch)>limit)


@router.post("/{id}/chat", status_code=201)
async def send(request: Request, id: str, data: ChatBody, user=Depends(attempt)):
    try:
        body = normalize(data.text)
        provider, model = await approve(request.app.state.provider,body)
        message = await asyncio.to_thread(persist,request.app.state.engine,id,user,body,provider,model)
    except Rejected:
        raise HTTPException(422,"Message rejected. Keep chat respectful and on topic.") from None
    except (Unavailable, SQLAlchemyError):
        raise HTTPException(503,"Chat is temporarily unavailable. Message not confirmed.") from None
    request.app.state.hub.chat_wake.set()
    return {"message":message}
