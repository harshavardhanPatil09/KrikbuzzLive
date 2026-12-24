"""Redis wakes a shared per-match reader. Periodic reads repair lost notifications."""
import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager


from fastapi import HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.config import redis_url
from app.reads import page
from app import chat
from app.ai.provider import configured


class Peer:
    def __init__(self):
        self.queue = asyncio.Queue(maxsize=128)
        self.overflow = asyncio.Event()
        self.chat_id = None
        self.commentary_id = None


def commentary(engine, mid, cursor=None):
    with engine.connect() as c:
        if cursor is None:
            return c.scalar(text("""SELECT coalesce(max(id),0) FROM outbox_events
                WHERE match_id=:mid AND event_type='commentary'"""), dict(mid=mid))
        return c.execute(text("""SELECT id,payload FROM outbox_events
            WHERE match_id=:mid AND event_type='commentary' AND id>:cursor
            ORDER BY id LIMIT 64"""), dict(mid=mid,cursor=cursor)).all()


def boards(engine, mid, start, end):
    with engine.connect() as c:
        return {seq:json.dumps(payload) for seq,payload in c.execute(text("""
            SELECT ball_seq,payload FROM outbox_events WHERE match_id=:mid
            AND event_type='leaderboard' AND ball_seq>:start AND ball_seq<=:end"""),
            dict(mid=mid,start=start,end=end))}


def latest(engine, mid):
    with engine.connect() as c:
        high = c.scalar(text("SELECT last_seq FROM matches WHERE id=:mid"), {"mid": mid})
        if high is None:
            raise HTTPException(404, "Unknown match")
        return high


class Hub:
    def __init__(self, engine, mid):
        self.engine, self.mid = engine, mid
        self.peers = set()
        self.wake = asyncio.Event()
        self.chat_wake = asyncio.Event()
        self.commentary_wake = asyncio.Event()
        self.cursor = None

    async def chat_pump(self):
        # Independent of ball replay. The client restores prior messages over HTTP.
        while True:
            try:
                await asyncio.wait_for(self.chat_wake.wait(), 1)
            except TimeoutError:
                pass
            self.chat_wake.clear()
            peers = [p for p in self.peers if p.chat_id is not None and not p.overflow.is_set()]
            if not peers:
                continue
            cursor = min(p.chat_id for p in peers)
            try:
                batch = await asyncio.to_thread(chat.rows, self.engine, self.mid, 64, None, cursor)
            except (SQLAlchemyError, HTTPException):
                logging.warning("Chat reconciliation unavailable")
                await asyncio.sleep(1)
                continue
            for message in batch:
                number = int(message["id"])
                frame = (None, json.dumps(dict(type="chat", matchId=self.mid, message=message)))
                for peer in peers:
                    if number <= peer.chat_id:
                        continue
                    try:
                        peer.queue.put_nowait(frame)
                        peer.chat_id = number
                    except asyncio.QueueFull:
                        peer.overflow.set()
            if len(batch) == 64:
                self.chat_wake.set()

    async def commentary_pump(self):
        while True:
            try:
                await asyncio.wait_for(self.commentary_wake.wait(), 1)
            except TimeoutError:
                pass
            self.commentary_wake.clear()
            peers = [p for p in self.peers if p.commentary_id is not None and not p.overflow.is_set()]
            if not peers:
                continue
            try:
                rows = await asyncio.to_thread(commentary, self.engine, self.mid,
                                               min(p.commentary_id for p in peers))
            except SQLAlchemyError:
                logging.warning("Commentary reconciliation unavailable")
                continue
            for number, payload in rows:
                frame = (None, json.dumps(payload))
                for peer in peers:
                    if number > peer.commentary_id:
                        try:
                            peer.queue.put_nowait(frame)
                            peer.commentary_id = number
                        except asyncio.QueueFull:
                            peer.overflow.set()
            if len(rows) == 64:
                self.commentary_wake.set()

    async def pump(self):
        while True:
            try:
                await asyncio.wait_for(self.wake.wait(), 0.35)
            except TimeoutError:
                pass
            self.wake.clear()
            if not self.peers or self.cursor is None:
                continue
            try:
                start = self.cursor
                high = await asyncio.to_thread(latest, self.engine, self.mid)
                if self.cursor != start:
                    continue
                while self.cursor < high:
                    start = self.cursor
                    rows = await asyncio.to_thread(page, self.engine, self.mid, self.cursor, high)
                    updates = {}
                    if any(row.get("status") in ("innings_end","game_end") or
                           (row.get("isLegal") and row.get("ballInOver")==6) for row in rows):
                        updates = await asyncio.to_thread(boards, self.engine, self.mid, start, rows[-1]["seq"])
                    if self.cursor != start:
                        break
                    if not rows:
                        raise RuntimeError("Missing history")
                    for event in rows:
                        if event["seq"] != self.cursor + 1:
                            raise RuntimeError("Sequence gap")
                        self.cursor += 1
                        frame = (self.cursor, json.dumps(event))
                        for peer in self.peers:
                            try:
                                peer.queue.put_nowait(frame)
                                if self.cursor in updates:
                                    peer.queue.put_nowait((None, updates[self.cursor]))
                            except asyncio.QueueFull:
                                peer.overflow.set()
            except (HTTPException, SQLAlchemyError, RuntimeError):
                logging.warning("Match reconciliation failed")
                for peer in self.peers:
                    peer.overflow.set()
                self.cursor = None
                await asyncio.sleep(0.3)

    async def send(self, ws, peer, cursor, high):
        # Register before reading high. Queue overlap is filtered by the applied cursor.
        while cursor < high:
            batch = await asyncio.to_thread(page, self.engine, self.mid, cursor, high)
            if not batch:
                raise RuntimeError("Missing history")
            for event in batch:
                if event["seq"] != cursor + 1:
                    raise RuntimeError("Sequence gap")
                await asyncio.wait_for(ws.send_json(event), 5)
                cursor += 1
        # Drain the buffered overlap before declaring the connection live.
        heartbeat_due = 0
        loop = asyncio.get_running_loop()
        while True:
            if peer.queue.empty() and loop.time() >= heartbeat_due:
                await asyncio.wait_for(ws.send_json(dict(type="heartbeat", matchId=self.mid,
                                                         lastSeq=cursor)), 5)
                heartbeat_due = loop.time() + 5
            try:
                if peer.queue.empty():
                    seq, frame = await asyncio.wait_for(peer.queue.get(), heartbeat_due-loop.time())
                else:
                    seq, frame = peer.queue.get_nowait()
            except TimeoutError:
                continue
            if seq is None:
                await asyncio.wait_for(ws.send_text(frame), 5)
                continue
            if seq <= cursor:
                continue
            if seq != cursor + 1:
                raise RuntimeError("Live gap")
            await asyncio.wait_for(ws.send_text(frame), 5)
            cursor = seq


async def listen(hub):
    try:
        from redis.asyncio import Redis
    except ImportError:
        logging.warning("Redis driver unavailable, using database reconciliation")
        return
    while True:
        try:
            async with Redis.from_url(redis_url(), socket_connect_timeout=2) as cache:
                async with cache.pubsub() as sub:
                    await sub.subscribe("krik.events")
                    hub.wake.set()
                    hub.chat_wake.set()
                    async for msg in sub.listen():
                        if msg["type"] == "message":
                            kind = json.loads(msg["data"]).get("type")
                            if kind == "commentary":
                                hub.commentary_wake.set()
                            elif kind == "chat":
                                hub.chat_wake.set()
                            else:
                                hub.wake.set()
        except Exception as exc:
            logging.warning("Redis reconnect after %s", type(exc).__name__)
            await asyncio.sleep(1)


@asynccontextmanager
async def lifespan(app):
    engine = app.state.engine
    hub = app.state.hub = Hub(engine, "demo")
    app.state.provider = configured()
    tasks = [asyncio.create_task(f(hub)) for f in (listen, Hub.pump, Hub.chat_pump, Hub.commentary_pump)]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if app.state.provider is not None:
            await app.state.provider.close()
        await asyncio.to_thread(engine.dispose)


async def disconnected(ws):
    while (await ws.receive())["type"] != "websocket.disconnect":
        pass


async def socket(ws: WebSocket):
    origin = ws.headers.get("origin")
    allowed = os.getenv("PUBLIC_ORIGIN", "http://localhost:8080").split(",")
    if origin and origin not in allowed:
        await ws.close(code=1008)
        return
    await ws.accept()
    hub = ws.app.state.hub
    raw = ws.query_params.get("since", "0")
    if ws.query_params.get("matchId") != hub.mid:
        await ws.send_json(dict(type="error", code="UNKNOWN_MATCH"))
        await ws.close(1008)
        return
    peer = Peer()
    hub.peers.add(peer)
    tasks = []
    try:
        high = await asyncio.to_thread(latest, hub.engine, hub.mid)
        if not raw.isascii() or not raw.isdecimal() or len(raw)>19 or int(raw)>high:
            await ws.send_json(dict(type="error", code="INVALID_CURSOR"))
            await ws.close(1008)
            return
        if hub.cursor is None:
            hub.cursor = high
        peer.commentary_id = await asyncio.to_thread(commentary, hub.engine, hub.mid)
        peer.chat_id = await asyncio.to_thread(chat.head, hub.engine, hub.mid)
        hub.chat_wake.set()
        hub.wake.set()
        tasks = [asyncio.create_task(coro) for coro in (
            hub.send(ws, peer, int(raw), high), disconnected(ws), peer.overflow.wait())]
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        if tasks[1] not in done:
            tasks[0].cancel()
            await asyncio.gather(tasks[0], return_exceptions=True)
            await ws.close(1013)
    except (HTTPException, SQLAlchemyError):
        await ws.close(1013)
    except (WebSocketDisconnect, OSError):
        pass
    finally:
        hub.peers.discard(peer)
        if not hub.peers:
            hub.cursor = None
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
