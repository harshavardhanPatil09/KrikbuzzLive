"""End-to-end checks in a disposable database, with no background simulator."""
from concurrent.futures import ThreadPoolExecutor
import os
import secrets
import time
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import text
from app.identity import signing_key
from app.predictions import settle
from app.store import deliver, seed


def check(engine):
    assert engine.url.database.endswith("_test")
    from app.main import app
    root = "/api/matches/demo"
    path = root+"/predictions"
    secret = secrets.token_urlsafe(30)
    suffix = secrets.token_hex(6)
    email = f"fan{suffix}@example.org"
    admin = f"admin{suffix}@example.org"
    with patch.dict(os.environ, ADMIN_EMAIL=admin, ADMIN_PASSWORD=secret):
        seed(engine)
    with TestClient(app) as client:
        def post(url, data=None, headers=None, expected=200):
            response = client.post(url, json=data, headers=headers)
            assert response.status_code == expected, (url,response.status_code,expected)
            return response.json()

        def register(address, name):
            data = dict(email=address,password=secret,name=name)
            response = post("/api/auth/signup",data,expected=201)
            assert response["user"]["role"] == "fan"
            assert set(response["user"]) == {"id","email","name","role"}
            return {"Authorization":"Bearer "+response["token"]}

        fan = register(email,"First")
        other = register("other"+email,"Second")
        signup = dict(email=email.upper(),password=secret,name="Duplicate")
        post("/api/auth/signup", signup, expected=409)
        post("/api/auth/signup", {**signup, "role":"admin"}, expected=422)
        post("/api/auth/login",dict(email=email,password=secret+"x"),expected=401)
        login = post("/api/auth/login",dict(email=email,password=secret))
        assert login["user"] == client.get("/api/auth/me",headers=fan).json()["user"]
        uid = login["user"]["id"]
        simulate = root+"/simulate"
        post(simulate,expected=401)
        post(simulate,headers=fan,expected=403)
        post(simulate,headers={"Authorization":fan["Authorization"]+"x"},expected=401)
        now = int(time.time())
        expired = jwt.encode(dict(sub=uid,iss="krikbuzz-live",aud="krikbuzz-web",
                                  iat=now-300,exp=now-1), signing_key(),algorithm="HS256")
        post(simulate,headers={"Authorization":"Bearer "+expired},expected=401)
        admin_login = post("/api/auth/login",dict(email=admin,password=secret))
        admin_headers = {"Authorization":"Bearer "+admin_login["token"]}
        post(simulate,headers=admin_headers)

        def play(*outcomes):
            with engine.begin() as c:
                for outcome in outcomes:
                    event = deliver(c,outcome)
            return event

        for _ in range(22):
            if client.get(root).json()["status"] == "game_end":
                break
            play("W")
        opening = play("0")
        game = opening["gameNumber"]
        assert opening["over"] == 1 and opening["innings"] == 1
        pick = dict(innings=1,over=2,bucket="6-10")
        post(path,pick,expected=401)
        post(path,pick,{**fan,"X-Game-Number":str(game-1)},409)
        post(path,{**pick,"over":3},fan,409)
        with ThreadPoolExecutor(2) as pool:
            codes = list(pool.map(lambda _:client.post(path,json=pick,headers=fan).status_code,range(2)))
        assert sorted(codes)==[201,409]
        post(path,{**pick,"bucket":"11+"},other,201)
        play(*(["0"]*5))
        with client.websocket_connect(f"/ws?matchId=demo&since={client.get(root).json()['lastSeq']}") as ws:
            assert ws.receive_json()["type"] == "heartbeat"
            play("Wd")
            post(path,pick,admin_headers,409)
            play("4","1","0","0","0","0")
            for _ in range(12):
                message = ws.receive_json()
                if message["type"] == "leaderboard":
                    break
            assert message["type"] == "leaderboard"
            assert [e["points"] for e in message["leaderboard"]] == [10,3]
            ws.close()
            for _ in range(100):
                if not app.state.hub.peers:
                    break
                time.sleep(.01)
            assert not app.state.hub.peers
        with engine.begin() as c:
            state = c.scalar(text("SELECT state FROM matches WHERE id='demo'"))
            oid = c.scalar(text("SELECT over_id FROM balls ORDER BY seq DESC LIMIT 1"))
            assert not settle(c,oid,state)
        board = client.get(root+"/leaderboard").json()
        assert board["leaderboard"] == message["leaderboard"]

        # Nine wickets span two overs. The tenth settles over 4 early and voids over 5.
        play(*(["W"]*6))
        post(path,{**pick,"over":4,"bucket":"0-5"},fan,201)
        play("W")
        post(path,{**pick,"over":5},fan,201)
        play("W","W","W")
        history = client.get(path+"/me",headers=fan).json()["predictions"]
        assert [p["actualBucket"] for p in history] == [None,"0-5","6-10"]
        assert [(p["status"],p["points"]) for p in history]==[("void",0),("settled",10),("settled",10)]
        assert client.get(root+"/leaderboard").json()["leaderboard"][0]["points"]==20
        play("6","Wd","0")
        assert client.get(root+"/leaderboard").json()["leaderboard"]==[]
        assert client.get(root+f"/leaderboard?gameNumber={game}").json()["leaderboard"][0]["points"]==20
        post(path,pick,fan,201)
        # A competing submission must re-check the window after the scoring lock releases.
        play(*(["0"]*5))
        with ThreadPoolExecutor(1) as pool:
            with engine.begin() as c:
                delivery = deliver(c,"Nb")
                assert delivery["over"] == 2 and not delivery["isLegal"]
                late = pool.submit(client.post,path,json=pick,headers=other)
                for _ in range(100):
                    blocked = c.scalar(text("SELECT count(*) FROM pg_stat_activity WHERE pg_backend_pid() = ANY(pg_blocking_pids(pid))"))
                    if blocked:
                        break
                    time.sleep(.01)
                assert blocked, "Expected a prediction waiting on the scoring lock"
            assert late.result(timeout=5).status_code == 409
        print("Phase 3 auth, roles, concurrency, settlement, rollover and live rankings passed")
