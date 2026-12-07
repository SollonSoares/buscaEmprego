from __future__ import annotations

import hashlib
import httpx

from app.terms import normalize_text

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}


def make_job_id(source: str, url: str, title: str = "") -> str:
    raw = f"{source}|{url}|{normalize_text(title)}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def build_async_client(timeout: float = 14.0) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        headers=DEFAULT_HEADERS,
        timeout=httpx.Timeout(timeout, connect=8.0),
        follow_redirects=True,
    )


def matches_location(text: str, city: str, uf: str) -> bool:
    """Check if text matches requested UF and/or city when provided."""
    norm = normalize_text(text)
    if uf:
        uf_norm = normalize_text(uf)
        # Match standalone UF token or '- UF' / '/UF'
        tokens = set(norm.replace("/", " ").replace("-", " ").replace(",", " ").split())
        if uf_norm not in tokens and uf_norm not in norm:
            return False
    if city:
        city_norm = normalize_text(city)
        if city_norm not in norm:
            return False
    return True
