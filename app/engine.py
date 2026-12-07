from __future__ import annotations

import asyncio

from app.connectors import build_async_client
from app.connectors.concursos import search_concursos_no_brasil, search_pci_concursos
from app.connectors.job_portals import search_catho, search_infojobs
from app.connectors.public_contracts import search_pncp
from app.connectors.web_social import search_telegram_channels, search_web_bing
from app.models import JobResult, SearchRequest, SearchResponse, SourceStatus
from app.storage import record_search
from app.terms import build_quick_links, expand_terms, normalize_text


def _score_result(item: JobResult, variants: list[str], city: str, uf: str) -> float:
    score = float(len(item.matched_terms) * 15)
    title_norm = normalize_text(item.title)
    snippet_norm = normalize_text(item.snippet)

    for v in variants[:8]:
        vn = normalize_text(v)
        if vn and vn in title_norm:
            score += 20.0
        elif vn and vn in snippet_norm:
            score += 8.0

    # Prefer direct official tenders / CLT / Concursos slightly over generic web links
    category_boost = {
        "concursos": 12.0,
        "portais_clt": 10.0,
        "contratos_diarios": 8.0,
        "web_telegram_wpp": 4.0,
    }
    score += category_boost.get(item.category, 0.0)

    if city and normalize_text(city) in normalize_text(f"{item.location} {item.title} {item.snippet}"):
        score += 25.0
    if uf and normalize_text(uf) in normalize_text(f"{item.uf} {item.location} {item.title}"):
        score += 10.0
    if item.salary:
        score += 4.0
    return round(score, 1)


def _deduplicate(items: list[JobResult]) -> list[JobResult]:
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    out: list[JobResult] = []
    for item in items:
        norm_url = item.url.rstrip("/").lower()
        norm_title = f"{normalize_text(item.title)}|{normalize_text(item.company_or_org)}"
        if norm_url in seen_urls or norm_title in seen_titles:
            continue
        seen_urls.add(norm_url)
        seen_titles.add(norm_title)
        out.append(item)
    return out


async def run_search(req: SearchRequest) -> SearchResponse:
    variants = expand_terms(req.terms, include_gender_variants=req.include_gender_variants)
    cats = set(req.categories)

    async with build_async_client() as client:
        tasks = []
        if "concursos" in cats:
            tasks.append(search_pci_concursos(client, variants, req.city, req.uf, req.max_per_source))
            tasks.append(search_concursos_no_brasil(client, variants, req.city, req.uf, req.max_per_source))
        if "contratos_diarios" in cats:
            tasks.append(search_pncp(client, variants, req.city, req.uf, req.max_per_source))
        if "portais_clt" in cats:
            tasks.append(search_infojobs(client, req.terms, variants, req.city, req.uf, req.max_per_source))
            tasks.append(search_catho(client, req.terms, variants, req.city, req.uf, req.max_per_source))
        if "web_telegram_wpp" in cats:
            tasks.append(
                search_telegram_channels(
                    client, req.telegram_channels, variants, req.city, req.uf, req.max_per_source
                )
            )
            tasks.append(search_web_bing(client, req.terms, variants, req.city, req.uf, req.max_per_source))

        outputs = await asyncio.gather(*tasks, return_exceptions=True)

    all_results: list[JobResult] = []
    statuses: list[SourceStatus] = []

    for out in outputs:
        if isinstance(out, Exception):
            continue
        items, status = out
        all_results.extend(items)
        statuses.append(status)

    deduped = _deduplicate(all_results)
    for item in deduped:
        item.score = _score_result(item, variants, req.city, req.uf)

    deduped.sort(key=lambda r: r.score, reverse=True)
    quick_links = build_quick_links(req.terms, variants, req.city, req.uf)

    try:
        record_search(req.terms, req.city, req.uf, len(deduped))
    except Exception:
        pass

    return SearchResponse(
        query_terms=req.terms,
        expanded_variants=variants,
        city=req.city,
        uf=req.uf,
        total=len(deduped),
        results=deduped,
        sources=statuses,
        quick_links=quick_links,
    )
