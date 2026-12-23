"""Exercise the actual routes with synthetic accounts and a controlled HTTP transport."""
from contextlib import nullcontext
import json
import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.ai.provider import Unavailable
from app.identity import token
from tests.test_moderation import response, service

PATH = "/api/matches/demo/chat"


class TestQuota:
    """Used only when running isolated tests without Redis."""
    def __init__(self):
        self.times = {}
        self.lock = Lock()

    def __call__(self, uid):
        with self.lock:
            now=time.monotonic()
            recent=[at for at in self.times.get(uid,[]) if now-at<10]
            if len(recent)>=5:
                return 10
            self.times[uid]=recent+[now]
            return 0


def model(req):
    data=json.loads(req.content)
    message=json.loads(data["messages"][1]["content"])["text"]
    if message=="unavailable":
        return response("invalid")
    allowed=message!="blocked fixture"
    return response(json.dumps(dict(allowed=allowed,category="safe" if allowed else "harassment",
                                    reason="Synthetic test")))


def account(engine):
    with engine.begin() as c:
        uid=c.scalar(text("""INSERT INTO users(email,name,password_hash)
            VALUES (:email,'Chat fan',:encoded) RETURNING id"""),
            dict(email=secrets.token_hex(12)+"@example.org",encoded=secrets.token_hex(40)))
    return {"Authorization":"Bearer "+token(uid)}


def check(engine, offline=False):
    from app.main import app
    assert engine.url.database.endswith("_test")
    sender,burst=account(engine),account(engine)
    quota=patch("app.chat.consume",new=TestQuota()) if offline else nullcontext()
    # No external provider traffic in these tests.
    with quota, patch("app.realtime.configured",side_effect=lambda:service(model)), TestClient(app) as client:
        def send(value,headers=sender):
            return client.post(PATH,headers=headers,json={"text":value})
        assert send("anonymous",{}).status_code==401
        assert client.get(PATH+"?after=0&before=2").status_code==400
        assert client.get(PATH+"?limit=101").status_code==422
        assert client.get("/api/matches/unknown/chat").status_code==404
        with patch("app.chat.consume",side_effect=Unavailable):
            assert send("quota unavailable").status_code==503
        high=client.get("/api/matches/demo").json()["lastSeq"]
        socket="/ws?matchId=demo&since="+str(high)
        with client.websocket_connect(socket) as left,client.websocket_connect(socket) as right:
            for ws in (left,right):
                assert ws.receive_json()["type"]=="heartbeat"
            assert send("blocked fixture").status_code==422
            assert send("unavailable").status_code==503
            assert send("kill yourself").status_code==422
            result=send("  Kya   shot! 🏏 ")
            assert result.status_code==201, result.status_code
            first=result.json()["message"]
            assert first["text"]=="Kya shot! 🏏"
            for ws in (left,right):
                packet=ws.receive_json()
                assert packet==dict(type="chat",matchId="demo",message=first)
            assert send("second").status_code==201
            limited=send("sixth")
            assert limited.status_code==429 and 1<=int(limited.headers["Retry-After"])<=10
            for ws in (left,right):
                assert ws.receive_json()["message"]["text"]=="second"
                ws.close()
            for _ in range(100):
                if not app.state.hub.peers:
                    break
                time.sleep(.01)
        assert client.get("/api/matches/demo").json()["lastSeq"]==high
        with ThreadPoolExecutor(6) as pool:
            codes=list(pool.map(lambda i:send(str(i),burst).status_code,range(6)))
        assert sorted(codes)==[201]*5+[429], codes
        recent=client.get(PATH+"?limit=2").json()
        assert recent["hasMore"]
        earlier=client.get(PATH+"?before="+recent["messages"][0]["id"]).json()["messages"]
        since=client.get(PATH+"?after="+first["id"]).json()["messages"]
        assert earlier+recent["messages"]==[first]+since
        assert len(since)==6
        with engine.connect() as c:
            assert c.scalar(text("SELECT count(*) FROM chat_messages"))==7
            assert c.scalar(text("SELECT count(*) FROM outbox_events WHERE event_type='chat'"))==7
            assert c.scalar(text("""SELECT count(*) FROM chat_messages WHERE body IN
                ('blocked fixture','unavailable','kill yourself','sixth')"""))==0
        with client.websocket_connect(socket) as again:
            assert again.receive_json()["type"]=="heartbeat"
            assert client.get(PATH+"?after="+first["id"]).json()["messages"]==since
            assert send("reconnected",account(engine)).status_code==201
            assert again.receive_json()["message"]["text"]=="reconnected"
        if not offline:
            time.sleep(10.1)
            assert send("quota reopened").status_code==201
        print("Chat HTTP, dual WS, reconnect, ordered history, 422/429/503 and concurrent quota passed",flush=True)


def live(engine):
    from app.main import app
    assert engine.url.database.endswith("_test")
    headers=account(engine)
    with TestClient(app) as client:
        if app.state.provider is None:
            raise RuntimeError("Configure LLM_PROVIDER, LLM_MODEL and LLM_API_KEY locally")
        before=client.get(PATH).json()["messages"]
        for message,expected in [("Kya shot! Beautiful cover drive.",201),
                                 ("You are a worthless moron, get out of this chat.",422)]:
            result=client.post(PATH,headers=headers,json={"text":message})
            if result.status_code != expected:
                raise RuntimeError(f"Expected moderation HTTP {expected}, received {result.status_code}")
        after=client.get(PATH).json()["messages"]
        assert after[:-1]==before and len(after)==len(before)+1
        assert after[-1]["text"]=="Kya shot! Beautiful cover drive."
        print("Live moderation passed for safe and abusive messages",flush=True)


if __name__ == "__main__":
    import os
    from alembic import command
    from alembic.config import Config
    from app.config import database
    from app.store import seed
    engine=database()
    if not engine.url.database.endswith("_test"):
        raise RuntimeError("Requires scratch database")
    command.upgrade(Config("alembic.ini"),"head")
    seed(engine)
    from app.chat import limiter
    redis=limiter()
    prefix="test:"+secrets.token_hex(16)+":"

    class ScopedRedis:
        def eval(self,script,count,key,*args):
            return redis.eval(script,count,prefix+key,*args)

    with patch("app.chat.limiter",return_value=ScopedRedis()):
        check(engine)
        if os.getenv("KRIK_LIVE_PROVIDER")=="1":
            live(engine)
