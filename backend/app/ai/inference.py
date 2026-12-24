"""Structured inference for match features only. Moderation has its own denial policy."""
from app.ai.provider import Unavailable


async def infer(primary, feature, prompt, data, schema, valid):
    for service in (primary, getattr(primary, "fallback", None)):
        if service is None:
            continue
        try:
            value = await service.generate(feature, prompt, data, schema)
            if valid(value):
                return value, service.settings.provider, service.settings.model
        except Unavailable:
            continue
    raise Unavailable()
