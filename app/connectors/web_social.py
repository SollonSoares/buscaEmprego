from __future__ import annotations

import asyncio
import base64
import time
import urllib.parse
from bs4 import BeautifulSoup
import httpx

from app.connectors import make_job_id, matches_location
from app.models import JobResult, SourceStatus
from app.terms import find_matched_terms


def _decode_bing_url(href: str) -> str:
    if "bing.com/ck/a" not in href:
        return href
    qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
    u = qs.get("u", [""])[0]
    if u.startswith("a1"):
        b64 = u[2:] + "=" * (-len(u[2:]) % 4)
        try:
            return base64.urlsafe_b64decode(b64).decode("utf-8", "ignore")
        except Exception:
            return href
    return href


async def search_telegram_channels(
    client: httpx.AsyncClient,
    channels: list[str],
    variants: list[str],
    city: str,
    uf: str,
    limit: int = 20,
) -> tuple[list[JobResult], SourceStatus]:
    t0 = time.perf_counter()
    source = "Telegram (Canais Públicos)"
    clean_channels = [c.strip().lstrip("@").split("/")[-1] for c in channels if c.strip()]
    if not clean_channels:
        return [], SourceStatus(source=source, category="web_telegram_wpp", ok=True, count=0, elapsed_ms=0)

    async def fetch_channel(ch: str) -> list[JobResult]:
        url = f"https://t.me/s/{urllib.parse.quote(ch)}"
        r = await client.get(url)
        if r.status_code != 200:
            return []
        soup = BeautifulSoup(r.text, "lxml")
        out: list[JobResult] = []
        for msg in reversed(soup.select(".tgme_widget_message_wrap")):
            txt_el = msg.select_one(".tgme_widget_message_text")
            if not txt_el:
                continue
            txt = txt_el.get_text(" ", strip=True)
            matched = find_matched_terms(txt, variants)
            if not matched:
                continue
            if (city or uf) and not matches_location(txt, city, uf):
                continue
            date_el = msg.select_one("a.tgme_widget_message_date")
            msg_url = date_el["href"] if date_el and date_el.has_attr("href") else url
            time_el = msg.select_one("time")
            pub = (time_el.get("datetime") or "")[:10] if time_el else ""
            out.append(
                JobResult(
                    id=make_job_id(source, msg_url, txt[:60]),
                    title=f"@{ch} — {', '.join(matched[:2])}",
                    company_or_org=f"Canal @{ch}",
                    location=f"{city} {uf}".strip() or "Brasil",
                    uf=uf.upper(),
                    published_at=pub,
                    source=source,
                    category="web_telegram_wpp",
                    contract_type="Telegram",
                    url=msg_url,
                    snippet=txt[:260],
                    matched_terms=matched,
                )
            )
        return out

    try:
        batches = await asyncio.gather(*[fetch_channel(c) for c in clean_channels[:6]], return_exceptions=True)
        results: list[JobResult] = []
        for b in batches:
            if not isinstance(b, Exception):
                results.extend(b)
        elapsed = int((time.perf_counter() - t0) * 1000)
        return results[:limit], SourceStatus(
            source=source, category="web_telegram_wpp", ok=True, count=len(results[:limit]), elapsed_ms=elapsed
        )
    except Exception as exc:
        elapsed = int((time.perf_counter() - t0) * 1000)
        return [], SourceStatus(
            source=source, category="web_telegram_wpp", ok=False, elapsed_ms=elapsed, error=str(exc)
        )


async def search_web_bing(
    client: httpx.AsyncClient,
    terms: list[str],
    variants: list[str],
    city: str,
    uf: str,
    limit: int = 20,
) -> tuple[list[JobResult], SourceStatus]:
    """Search Bing BR for PDF editais, municipal notices, Gupy/Indeed/WhatsApp/Telegram links."""
    t0 = time.perf_counter()
    source = "Web / PDFs / Grupos (Bing BR)"
    loc = " ".join(p for p in [city.strip(), uf.strip()] if p).strip()
    base_term = terms[0].replace("(a)", "").strip() if terms else "Merendeiro"
    second_term = terms[1].replace("(a)", "").strip() if len(terms) > 1 else "Auxiliar de Alimentação Escolar"

    queries = [
        ("Edital / Processo Seletivo", f"edital processo seletivo {base_term} {loc}".strip()),
        ("Edital PDF / Diário", f"edital {second_term} {loc} pdf".strip()),
        ("Vaga / Terceirizada / Grupo", f"vaga emprego {base_term} {loc}".strip()),
    ]

    async def run_q(label: str, q: str) -> list[JobResult]:
        r = await client.get(
            "https://www.bing.com/search",
            params={"q": q, "mkt": "pt-BR", "setlang": "pt-BR"},
        )
        if r.status_code != 200:
            return []
        soup = BeautifulSoup(r.text, "lxml")
        out: list[JobResult] = []
        for algo in soup.select("li.b_algo"):
            a = algo.select_one("h2 a")
            if not a:
                continue
            title = a.get_text(" ", strip=True)
            href = _decode_bing_url(a.get("href", ""))
            if not href.startswith("http"):
                continue
            p = algo.select_one(".b_caption p")
            snippet = p.get_text(" ", strip=True) if p else ""
            combined = f"{title} {snippet} {href}"
            matched = find_matched_terms(combined, variants)
            # Only keep results that actually match our job/role domain keywords
            if not matched and not any(w in combined.lower() for w in ["merend", "alimentacao escolar", "manipulador de alimentos", "cozinheiro", "cozinheira"]):
                continue
            ctype = "PDF / Edital Web" if ".pdf" in href.lower() else (
                "Telegram / WhatsApp" if ("t.me/" in href or "whatsapp" in href.lower()) else label
            )
            out.append(
                JobResult(
                    id=make_job_id(source, href, title),
                    title=title,
                    company_or_org=urllib.parse.urlparse(href).netloc,
                    location=loc or "Brasil",
                    uf=uf.upper(),
                    published_at="Web",
                    source=source,
                    category="web_telegram_wpp",
                    contract_type=ctype,
                    url=href,
                    snippet=snippet[:260],
                    matched_terms=matched or [base_term],
                )
            )
        return out

    try:
        batches = await asyncio.gather(*[run_q(lbl, q) for lbl, q in queries], return_exceptions=True)
        results: list[JobResult] = []
        seen: set[str] = set()
        for batch in batches:
            if isinstance(batch, Exception):
                continue
            for item in batch:
                if item.id not in seen:
                    seen.add(item.id)
                    results.append(item)
        elapsed = int((time.perf_counter() - t0) * 1000)
        return results[:limit], SourceStatus(
            source=source, category="web_telegram_wpp", ok=True, count=len(results[:limit]), elapsed_ms=elapsed
        )
    except Exception as exc:
        elapsed = int((time.perf_counter() - t0) * 1000)
        return [], SourceStatus(
            source=source, category="web_telegram_wpp", ok=False, elapsed_ms=elapsed, error=str(exc)
        )
