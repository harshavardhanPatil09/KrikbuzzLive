import os
import unittest
from unittest.mock import patch

class Http(unittest.TestCase):
    def test_health(self):
        from fastapi.testclient import TestClient
        with patch.dict(os.environ, DATABASE_URL="postgresql+psycopg://localhost/krik_test",
                        REDIS_URL="redis://localhost:6379/0"):
            from app.main import app
            with TestClient(app) as client:
                result = client.get("/api/health")
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.json(), {"status":"ok"})
