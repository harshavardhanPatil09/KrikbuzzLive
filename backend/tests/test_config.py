import os
import unittest
from unittest.mock import patch
from app.config import database_url, interval, redis_url


class Config(unittest.TestCase):
    def test_interval(self):
        for value in ("0", "-1", "3", "nan", "bad"):
            with patch.dict(os.environ, BALL_INTERVAL_SECONDS=value):
                with self.assertRaises(ValueError):
                    interval()

    def test_database(self):
        with patch.dict(os.environ, DATABASE_URL="sqlite:///local"):
            with self.assertRaises(ValueError):
                database_url()

    def test_redis(self):
        with patch.dict(os.environ, REDIS_URL="http://localhost"):
            with self.assertRaises(ValueError):
                redis_url()
