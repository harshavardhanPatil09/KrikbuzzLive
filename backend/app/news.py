"""Real live cricket news aggregator backed by public RSS feeds.

Fetches BBC Sport Cricket and ESPNcricinfo RSS feeds with a 5-minute in-memory
cache. Returns real headlines, summaries, publication dates, article URLs, and
thumbnails when available. Never fabricates articles when feeds are unreachable.
"""
import asyncio
import html
import logging
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Query

router = APIRouter()

FEEDS = [
    ("BBC Sport", "https://feeds.bbci.co.uk/sport/cricket/rss.xml"),
    ("ESPNcricinfo", "https://www.espncricinfo.com/rss/content/story/feeds/0.xml"),
]
MEDIA_NS = "{http://search.yahoo.com/mrss/}"
CACHE_TTL_SECONDS = 300
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")

_cache: dict = {"expires": 0.0, "articles": [], "updatedAt": None}


def _clean_text(value: str | None, max_len: int = 220) -> str:
    if not value:
        return ""
    stripped = html.unescape(TAG_RE.sub(" ", value))
    normalized = WS_RE.sub(" ", stripped).strip()
    if len(normalized) <= max_len:
        return normalized
    return normalized[: max_len - 1].rstrip() + "…"


def _safe_https_url(raw: str | None) -> str | None:
    if not raw:
        return None
    u = raw.strip()
    parsed = urlparse(u)
    if parsed.scheme in ("https", "http") and parsed.netloc:
        return u
    return None


def _parse_pubdate(raw: str | None) -> tuple[float, str]:
    if not raw:
        return 0.0, ""
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp(), dt.astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError):
        return 0.0, ""


def _extract_image(item: ET.Element) -> str | None:
    thumb = item.find(f"{MEDIA_NS}thumbnail")
    if thumb is not None:
        url = _safe_https_url(thumb.attrib.get("url"))
        if url:
            return url
    media = item.find(f"{MEDIA_NS}content")
    if media is not None:
        url = _safe_https_url(media.attrib.get("url"))
        if url:
            return url
    enc = item.find("enclosure")
    if enc is not None and (enc.attrib.get("type", "").startswith("image/") or not enc.attrib.get("type")):
        url = _safe_https_url(enc.attrib.get("url"))
        if url:
            return url
    return None


def _parse_feed(source: str, xml_text: str) -> list[dict]:
    if "<!ENTITY" in xml_text or "<!DOCTYPE" in xml_text:
        # Refuse XML containing DTD/entity declarations.
        return []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []
    items = []
    for item in root.findall(".//item")[:10]:
        title = _clean_text(item.findtext("title"), 160)
        link = _safe_https_url(item.findtext("link"))
        if not title or not link:
            continue
        summary = _clean_text(item.findtext("description"), 200)
        ts, iso = _parse_pubdate(item.findtext("pubDate"))
        image = _extract_image(item)
        items.append({
            "source": source,
            "title": title,
            "summary": summary,
            "url": link,
            "image": image,
            "publishedAt": iso or None,
            "_ts": ts,
        })
    return items


async def _fetch_feed(client: httpx.AsyncClient, source: str, url: str) -> list[dict]:
    try:
        res = await client.get(url)
        if res.status_code != 200:
            return []
        return _parse_feed(source, res.text)
    except Exception as exc:
        logging.warning("Cricket news feed unavailable source=%s error=%s", source, type(exc).__name__)
        return []


async def fetch_articles() -> tuple[list[dict], str | None]:
    now = time.monotonic()
    if now < _cache["expires"] and _cache["articles"]:
        return _cache["articles"], _cache["updatedAt"]

    async with httpx.AsyncClient(
        timeout=8.0,
        follow_redirects=True,
        headers={"User-Agent": "KrikbuzzLive/1.0 (+cricket-match-centre)"},
    ) as client:
        batches = await asyncio.gather(*(_fetch_feed(client, src, url) for src, url in FEEDS))

    merged = []
    seen = set()
    for batch in batches:
        for article in batch:
            key = article["title"].lower()
            if key in seen:
                continue
            seen.add(key)
            merged.append(article)

    merged.sort(key=lambda a: a["_ts"], reverse=True)
    cleaned = [
        {k: v for k, v in a.items() if k != "_ts"}
        for a in merged[:12]
    ]
    updated = datetime.now(timezone.utc).isoformat()
    if cleaned:
        _cache["articles"] = cleaned
        _cache["updatedAt"] = updated
        _cache["expires"] = now + CACHE_TTL_SECONDS
    return cleaned, updated


@router.get("/api/news")
async def cricket_news(limit: int = Query(8, ge=1, le=12)):
    articles, updated = await fetch_articles()
    return {
        "articles": articles[:limit],
        "source": "live" if articles else "unavailable",
        "updatedAt": updated,
    }
