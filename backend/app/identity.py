"""Authentication and account throttling. Never accept a role from a signup body."""
import hashlib
import os
import secrets
import time
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import text

bearer = HTTPBearer(auto_error=False)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    password: str = Field(min_length=1,max_length=256)


class Signup(Credentials):
    password: str = Field(min_length=8,max_length=256)
    name: str = Field(min_length=1,max_length=80)

    @field_validator("name")
    @classmethod
    def clean(cls, value):
        if not value.strip() or not value.isprintable():
            raise ValueError("Enter a display name")
        return value.strip()


@lru_cache
def passwords():
    from argon2 import PasswordHasher
    return PasswordHasher()


@lru_cache
def dummy_hash():
    return passwords().hash(secrets.token_urlsafe(32))


def verify(encoded, password):
    from argon2.exceptions import VerificationError, InvalidHashError
    try:
        return passwords().verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False


def signing_key():
    secret = os.environ.get("JWT_SECRET", "")
    if len(secret.encode()) < 32:
        raise HTTPException(503, "Authentication is not configured")
    return secret


def token(uid):
    now = int(time.time())
    return jwt.encode(dict(sub=str(uid), iat=now, exp=now+1800,
                           iss="krikbuzz-live", aud="krikbuzz-web"),
                      signing_key(), algorithm="HS256")


def current(request: Request, auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    denied = HTTPException(401, "Invalid or expired session", headers={"WWW-Authenticate":"Bearer"})
    if auth is None:
        raise denied
    try:
        claims = jwt.decode(auth.credentials, signing_key(), algorithms=["HS256"],
                            issuer="krikbuzz-live", audience="krikbuzz-web",
                            options={"require":["exp","iat","sub","iss","aud"]})
        uid = int(claims["sub"])
        if not 0 < uid < 2**63:
            raise denied
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise denied
    with request.app.state.engine.connect() as c:
        user = c.execute(text("SELECT id,name,email,role FROM users WHERE id=:uid"),
                         dict(uid=uid)).first()
    if not user:
        raise denied
    return user


def public(user):
    return dict(id=str(user.id), name=user.name, email=user.email, role=user.role)


def throttle(engine, client, email):
    # Only use the actual peer address. Do not trust arbitrary forwarded headers.
    with engine.begin() as c:
        c.execute(text("DELETE FROM auth_limits WHERE expires<=now()"))
        for scope, value, maximum in (("peer",client,120),("email",email,10)):
            subject = scope + hashlib.sha256(value.encode()).hexdigest()
            count = c.scalar(text("""INSERT INTO auth_limits AS a VALUES (:key,now()+interval '60 seconds',1)
                ON CONFLICT(subject) DO UPDATE SET attempts=a.attempts+1 RETURNING attempts"""),
                dict(key=subject))
            if count > maximum:
                raise HTTPException(429, "Try again later", headers={"Retry-After":"60"})


def authenticate(request, data, create):
    signing_key()
    email = str(data.email).strip().lower()
    engine = request.app.state.engine
    throttle(engine, request.client.host if request.client else "local", email)
    if create:
        encoded = passwords().hash(data.password)
        with engine.begin() as c:
            user = c.execute(text("""INSERT INTO users(email,name,password_hash)
                VALUES (:email,:name,:encoded) ON CONFLICT(email) DO NOTHING
                RETURNING id,email,name,role"""), dict(email=email,name=data.name,encoded=encoded)).first()
            if not user:
                raise HTTPException(409,"Email already registered")
    else:
        with engine.connect() as c:
            user = c.execute(text("SELECT * FROM users WHERE email=:email"),dict(email=email)).first()
        if not verify(user.password_hash if user else dummy_hash(), data.password) or not user:
            raise HTTPException(401,"Invalid email or password")
    return dict(token=token(user.id),user=public(user))
