"""Browser-only fixtures. Runs exclusively inside tests.run_db's disposable DB."""
import hashlib
import hmac
import json
import os
import secrets
from contextlib import ExitStack
from unittest.mock import patch
from sqlalchemy import text
from app import identity
from tests.phase4 import model as moderate, TestQuota
from tests.phase5 import model as cricket
from tests.phase5_browser import check_browser


def model(req):
    body=json.loads(json.loads(req.content)["messages"][1]["content"])
    return moderate(req) if "text" in body else cricket(req)


class LocalHash:
    def hash(self,password):
        salt=secrets.token_hex(16)
        return salt+"."+self.encode(password,salt)

    def encode(self,password,salt):
        return hashlib.scrypt(password.encode(),salt=salt.encode(),n=16384,r=8,p=1).hex()

    def verify(self,stored,password):
        salt,digest=stored.split(".")
        return hmac.compare_digest(self.encode(password,salt),digest)


def exercise(engine):
    if not engine.url.database.endswith("_test") or engine.url.host not in ("localhost","127.0.0.1"):
        raise RuntimeError("Browser tests require an isolated local test database")
    with ExitStack() as stack:
        try:
            import argon2
        except ImportError:
            from types import SimpleNamespace
            local=LocalHash()
            stack.enter_context(patch.dict("sys.modules",argon2=SimpleNamespace(PasswordHasher=LocalHash)))
            stack.enter_context(patch("app.identity.passwords",return_value=local))
            stack.enter_context(patch("app.identity.verify",new=local.verify))
            print("Using isolated scrypt fixture")
        stack.enter_context(patch("app.chat.consume",new=TestQuota()))
        stack.enter_context(patch("tests.phase5_browser.model",new=model))
        email=secrets.token_hex(12)+"@example.org"
        password=secrets.token_urlsafe(24)
        with engine.begin() as c:
            c.execute(text("""INSERT INTO users(email,name,password_hash,role)
                VALUES (:email,'Match official',:encoded,'admin')"""),
                dict(email=email,encoded=identity.passwords().hash(password)))
        stack.enter_context(patch.dict(os.environ,KRIK_TEST_USER=email,KRIK_TEST_PASS=password))
        check_browser(engine)
        from tests.phase3 import check
        check(engine)
