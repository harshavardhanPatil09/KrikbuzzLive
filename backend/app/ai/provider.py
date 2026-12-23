"""Bounded structured inference. The caller provides the response schema."""
import asyncio
import json
import logging
import os
import re
import time
from collections import defaultdict, deque
from typing import TypeVar

import httpx
from pydantic import BaseModel, Field, SecretStr, ValidationError

Result = TypeVar("Result", bound=BaseModel)


class Unavailable(Exception):
    """No verified result. Never include client text, transport details or credentials."""


class Settings(BaseModel):
    provider: str
    model: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_./-]{0,127}$")
    key: SecretStr
    timeout: float = Field(gt=0, le=30)
    concurrency: int = Field(ge=1, le=32)
    rpm: int = Field(ge=1, le=10000)


def configured():
    try:
        options = Settings(provider=os.getenv("LLM_PROVIDER","groq").lower(),
                           model=os.getenv("LLM_MODEL",""), key=os.getenv("LLM_API_KEY","").strip(),
                           timeout=os.getenv("LLM_TIMEOUT_SECONDS","6"),
                           concurrency=os.getenv("LLM_CONCURRENCY","4"),
                           rpm=os.getenv("LLM_REQUESTS_PER_MINUTE","60"))
    except ValidationError:
        return None
    if not options.key.get_secret_value() or options.provider not in ("groq","gemini"):
        return None
    if options.provider == "gemini" and not re.fullmatch(r"[A-Za-z0-9_.-]+", options.model):
        return None
    primary = Provider(options)
    if options.provider == "gemini" and os.getenv("GROQ_PROVIDER", "").lower() == "groq":
        try:
            backup = Settings(provider="groq", model=os.getenv("GROQ_MODEL", ""),
                              key=os.getenv("GROQ_API_KEY", "").strip(),
                              timeout=os.getenv("GROQ_TIMEOUT_SECONDS", "8"),
                              concurrency=options.concurrency,
                              rpm=os.getenv("GROQ_REQUESTS_PER_MINUTE", "30"))
        except ValidationError:
            return primary
        if backup.key.get_secret_value():
            primary.fallback = Provider(backup)
    return primary


def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate field")
    return obj


class Provider:
    def __init__(self, settings: Settings, transport=None):
        self.settings = settings
        self.fallback = None
        self.slots = asyncio.Semaphore(settings.concurrency)
        self.calls = defaultdict(deque)
        self.client = httpx.AsyncClient(timeout=settings.timeout, transport=transport,
                                        trust_env=False, follow_redirects=False)

    async def close(self):
        try:
            await self.client.aclose()
        finally:
            if self.fallback is not None:
                await self.fallback.close()

    def reserve(self, feature):
        now = time.monotonic()
        times = self.calls[feature]
        while times and times[0] <= now - 60:
            times.popleft()
        if len(times) >= self.settings.rpm:
            raise Unavailable()
        times.append(now)

    async def generate(self, feature: str, instructions: str, data: dict,
                       schema: type[Result]) -> Result:
        try:
            async with asyncio.timeout(self.settings.timeout):
                async with self.slots:
                    self.reserve(feature)
                    raw = await self._request(instructions, json.dumps(data,ensure_ascii=False))
                    return schema.model_validate(json.loads(raw,object_pairs_hook=unique_fields), strict=True)
        except (httpx.HTTPError, TimeoutError, ValueError, TypeError, IndexError,
                KeyError, AttributeError, RecursionError, Unavailable) as error:
            logging.warning("Inference unavailable provider=%s feature=%s failure=%s",
                            self.settings.provider, feature, type(error).__name__)
            raise Unavailable() from None

    async def _request(self, system, content):
        s = self.settings
        key = s.key.get_secret_value()
        if s.provider == "groq":
            url = "https://api.groq.com/openai/v1/chat/completions"
            headers = {"Authorization":"Bearer "+key}
            body = {"model":s.model, "temperature":0, "max_tokens":192,
                    "response_format":{"type":"json_object"},
                    "messages":[{"role":"system","content":system},{"role":"user","content":content}]}
            if s.model.startswith("openai/gpt-oss-"):
                body.pop("max_tokens")
                body.update(max_completion_tokens=1024, reasoning_effort="low")
        elif s.provider == "gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{s.model}:generateContent"
            headers = {"x-goog-api-key":key}
            body = {"systemInstruction":{"parts":[{"text":system}]},
                    "contents":[{"role":"user","parts":[{"text":content}]}],
                    "generationConfig":{"temperature":0,"maxOutputTokens":512,
                                        "responseMimeType":"application/json"}}
        else:
            raise Unavailable()
        async with self.client.stream("POST",url,headers=headers,json=body) as response:
            response.raise_for_status()
            payload = bytearray()
            async for chunk in response.aiter_bytes():
                if len(payload)+len(chunk)>65536:
                    raise Unavailable()
                payload.extend(chunk)
        result = json.loads(payload)
        if s.provider == "groq":
            item = result["choices"][0]
            if item["finish_reason"] != "stop":
                raise Unavailable()
            return item["message"]["content"]
        item = result["candidates"][0]
        if item["finishReason"] != "STOP":
            raise Unavailable()
        return "".join(part["text"] for part in item["content"]["parts"] if not part.get("thought"))
