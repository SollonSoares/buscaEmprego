from __future__ import annotations

import asyncio
import time
import urllib.parse
from bs4 import BeautifulSoup
import httpx

from app.connectors import make_job_id, matches_location
from app.models import JobResult, SourceStatus
from app.terms import find_matched_terms, normalize_text


def _build_portal_queries(terms: list[str], variants: list[str]) -> list[str]:
    """Ensure every primary user term (plus gender/core forms) is queried on CLT portals."""
    base_queries: list[str] = []
    seen: set[str] = set()

    def add_q(q: str) -> None:
        clean = " ".join(q.split()).strip()
        key = normalize_text(clean)
        if clean and key not in seen and "(a)" not in key and "/a" not in key:
            seen.add(key)
            base_queries.append(clean)

    for t in terms:
        clean_t = t.strip()
        if not clean_t:
            continue
        if "(a)" in clean_t.lower():
            fem = clean_t.replace("o(a)", "a").replace("O(a)", "a").replace("(a)", "a")
            masc = clean_t.replace("(a)", "")
            add_q(fem)
            add_q(masc)
        else:
            add_q(clean_t)
        # Also include root noun if ending in 'Escolar' (portals often list 'Cozinheiro' instead of 'Cozinheiro Escolar')
        if normalize_text(clean_t).endswith(" escolar"):
            no_esc = clean_t[: -len(" escolar")].strip()
            if "(a)" in no_esc.lower():
                add_q(no_esc.replace("o(a)", "a").replace("(a)", "a"))
                add_q(no_esc.replace("(a)", ""))
            else:
                add_q(no_esc)

    for v in variants:
        add_q(v)
        if len(base_queries) >= 8:
            break

    return base_queries[:8] or ["Merendeira", "Manipulador de Alimentos", "Cozinheiro"]


async def search_infojobs(
    client: httpx.AsyncClient,
    terms: list[str],
    variants: list[str],
    city: str,
    uf: str,
    limit: int = 25,
) -> tuple[list[JobResult], SourceStatus]:
    t0 = time.perf_counter()
    source = "InfoJobs"
    queries = _build_portal_queries(terms, variants)

    async def fetch_query(q: str) -> list[JobResult]:
        loc_hint = city or uf
        params = {"palabra": f"{q} {loc_hint}".strip() if loc_hint else q}
        r = await client.get("https://www.infojobs.com.br/empregos.aspx", params=params)
        if r.status_code != 200:
            return []
        soup = BeautifulSoup(r.text, "lxml")
        out: list[JobResult] = []
        for card in soup.select(".js_rowCard, [data-href]"):
            href = card.get("data-href") or ""
            if not href:
                a = card.find("a", href=True)
                href = a["href"] if a else ""
            if not href:
                continue
            if href.startswith("/"):
                href = "https://www.infojobs.com.br" + href

            title_el = card.select_one("h2, .h3, a.text-decoration-none")
            title = title_el.get_text(" ", strip=True) if title_el else ""
            full_text = card.get_text(" | ", strip=True)
            if not title:
                title = full_text.split("|")[0].strip()

            if (city or uf) and not matches_location(full_text, city, uf):
                continue

            parts = [" ".join(p.split()) for p in full_text.split("|") if p.strip()]
            loc_str = next(
                (p for p in parts if p != title and " - " in p and len(p) < 45 and "R$" not in p),
                "",
            )
            salary_str = next((p for p in parts if "R$" in p), "")
            company_str = ""
            for p in parts:
                if p not in (title, loc_str, salary_str, "NOVA") and "Km de você" not in p and len(p) > 2:
                    if not any(ch.isdigit() for ch in p[:3]) and p != "Empresa":
                        company_str = p
                        break

            matched = find_matched_terms(f"{title} {full_text}", variants)
            if not matched:
                continue
            out.append(
                JobResult(
                    id=make_job_id(source, href, title),
                    title=title,
                    company_or_org=company_str,
                    location=loc_str or f"{city} {uf}".strip() or "Brasil",
                    uf=loc_str.split("-")[-1].strip()[:2] if "-" in loc_str else uf.upper(),
                    salary=salary_str,
                    published_at="Recente",
                    source=source,
                    category="portais_clt",
                    contract_type="CLT / Terceirizada",
                    url=href,
                    snippet=full_text[:240],
                    matched_terms=matched,
                )
            )
        return out

    try:
        batches = await asyncio.gather(*[fetch_query(q) for q in queries[:8]], return_exceptions=True)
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
            source=source, category="portais_clt", ok=True, count=len(results[:limit]), elapsed_ms=elapsed
        )
    except Exception as exc:
        elapsed = int((time.perf_counter() - t0) * 1000)
        return [], SourceStatus(
            source=source, category="portais_clt", ok=False, elapsed_ms=elapsed, error=str(exc)
        )


async def search_catho(
    client: httpx.AsyncClient,
    terms: list[str],
    variants: list[str],
    city: str,
    uf: str,
    limit: int = 25,
) -> tuple[list[JobResult], SourceStatus]:
    t0 = time.perf_counter()
    source = "Catho"
    queries = _build_portal_queries(terms, variants)

    async def fetch_query(q: str) -> list[JobResult]:
        slug = normalize_text(q).replace(" ", "-")
        uf_part = f"{uf.lower().strip()}/" if uf.strip() else ""
        url = f"https://www.catho.com.br/vagas/{urllib.parse.quote(slug)}/{uf_part}"
        params = {"q": city.strip()} if city.strip() else None
        r = await client.get(url, params=params)
        if r.status_code != 200:
            return []
        soup = BeautifulSoup(r.text, "lxml")
        out: list[JobResult] = []
        for art in soup.select("article"):
            a = art.find("a", href=True)
            if not a:
                continue
            href = a["href"]
            if href.startswith("/"):
                href = "https://www.catho.com.br" + href
            full_text = art.get_text(" | ", strip=True)
            if "VAGA PATROCINADA" in full_text and uf and not matches_location(full_text, city, uf):
                # Skip national sponsored ads from other states when filtering by UF
                if uf.upper() != "DF" or ("brasilia" not in normalize_text(full_text) and "df" not in normalize_text(full_text)):
                    continue
            if city and not matches_location(full_text, city, ""):
                continue

            parts = [" ".join(p.split()) for p in full_text.split("|") if p.strip()]
            pub = next((p for p in parts if "Publicada" in p), "")
            salary_str = next((p for p in parts if "R$" in p), "")
            loc_str = next((p for p in parts if p.startswith("- ")), "").lstrip("- ").strip()
            title = a.get_text(" ", strip=True)
            if not title or len(title) < 3:
                title = next((p for p in parts if p not in (pub, salary_str, "Recrutador ativo")), q)

            company_str = ""
            for p in parts:
                if p not in (pub, title, salary_str) and not p.startswith("- ") and "vaga" not in p.lower() and "benef" not in p.lower() and "candidat" not in p.lower() and "cv" not in p.lower() and "recrutador" not in p.lower():
                    company_str = p
                    break

            matched = find_matched_terms(f"{title} {full_text}", variants)
            if not matched:
                continue
            out.append(
                JobResult(
                    id=make_job_id(source, href, title),
                    title=title,
                    company_or_org=company_str,
                    location=loc_str or f"{city} {uf}".strip() or "Brasil",
                    uf=uf.upper(),
                    salary=salary_str,
                    published_at=pub.replace("Publicada em ", ""),
                    source=source,
                    category="portais_clt",
                    contract_type="CLT / Terceirizada",
                    url=href,
                    snippet=full_text[:240],
                    matched_terms=matched,
                )
            )
        return out

    try:
        batches = await asyncio.gather(*[fetch_query(q) for q in queries[:8]], return_exceptions=True)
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
            source=source, category="portais_clt", ok=True, count=len(results[:limit]), elapsed_ms=elapsed
        )
    except Exception as exc:
        elapsed = int((time.perf_counter() - t0) * 1000)
        return [], SourceStatus(
            source=source, category="portais_clt", ok=False, elapsed_ms=elapsed, error=str(exc)
        )
