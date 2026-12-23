import asyncio
import unittest
from unittest.mock import patch
from app.realtime import Hub, Peer


class Replay(unittest.IsolatedAsyncioTestCase):
    async def test_overlap(self):
        hub = Hub(None, "demo")
        peer = Peer()
        received = []
        complete = asyncio.Event()

        class Socket:
            async def send_json(self, event):
                if event["type"] == "ball":
                    received.append(event["seq"])
                    if event["seq"] == 2:
                        for seq in (3, 4, 4, 5):
                            peer.queue.put_nowait((seq, str(seq)))
                else:
                    complete.set()

            async def send_text(self, value):
                received.append(int(value))

        with patch("app.realtime.page", return_value=[dict(type="ball", seq=n) for n in (2,3)]):
            task = asyncio.create_task(hub.send(Socket(), peer, 1, 3))
            await asyncio.wait_for(complete.wait(), 2)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.assertEqual(received, [2,3,4,5])

    async def test_missing_notification_and_bounded_queue(self):
        hub = Hub(None, "demo")
        hub.cursor = 0
        slow, fast = Peer(), Peer()
        for i in range(slow.queue.maxsize):
            slow.queue.put_nowait((i, ""))
        hub.peers.update((slow, fast))
        with patch("app.realtime.latest", return_value=1), patch(
                "app.realtime.page", return_value=[dict(seq=1)]):
            task = asyncio.create_task(hub.pump())
            try:
                seq, _ = await asyncio.wait_for(fast.queue.get(), 2)
                self.assertEqual(seq, 1)
                self.assertTrue(slow.overflow.is_set())
                hub.wake.set()
                await asyncio.sleep(.1)
                self.assertTrue(fast.queue.empty())
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def test_gap_stops_sender(self):
        peer = Peer()
        peer.queue.put_nowait((4, ""))
        with self.assertRaisesRegex(RuntimeError, "Live gap"):
            await Hub(None, "demo").send(None, peer, 2, 2)


class Policy(unittest.TestCase):
    def test_invalid_connections(self):
        import os
        from fastapi.testclient import TestClient
        with patch.dict(os.environ, DATABASE_URL="postgresql+psycopg://localhost/krik_test",
                        REDIS_URL="redis://localhost:6379/0"), patch("app.realtime.latest", return_value=5):
            from app.main import app
            with TestClient(app) as client:
                for cursor in ("-1","bad","6","1.2"):
                    with client.websocket_connect("/ws?matchId=demo&since="+cursor) as ws:
                        self.assertEqual(ws.receive_json()["code"],"INVALID_CURSOR")
                with client.websocket_connect("/ws?matchId=other") as ws:
                    self.assertEqual(ws.receive_json()["code"],"UNKNOWN_MATCH")
