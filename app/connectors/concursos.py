from __future__ import annotations

import asyncio
import re
import time
from bs4 import BeautifulSoup
import httpx

from app.connectors import make_job_id, matches_location
from app.models import JobResult, SourceStatus
from app.terms import find_matched_terms, normalize_text

_UF_TO_PCI_REGION = {
    "SP": "sudeste", "RJ": "sudeste", "MG": "sudeste", "ES": "sudeste",
    "PR": "sul", "SC": "sul", "RS": "sul",
    "BA": "nordeste", "SE": "nordeste", "AL": "nordeste", "PE": "nordeste",
    "PB": "nordeste", "RN": "nordeste", "CE": "nordeste", "PI": "nordeste", "MA": "nordeste",
    "DF": "centro-oeste", "GO": "centro-oeste", "MT": "centro-oeste", "MS": "centro-oeste",
    "AM": "norte", "PA": "norte", "AC": "norte", "RO": "norte", "RR": "norte", "AP": "norte", "TO": "norte",
}


async def search_pci_concursos(
    client: httpx.AsyncClient,
    variants: list[str],
    city: str,
    uf: str,
    limit: int = 25,
) -> tuple[list[JobResult], SourceStatus]:
    t0 = time.perf_counter()
    source = "PCI Concursos"
    region = _UF_TO_PCI_REGION.get(uf.upper().strip(), "")
    url = f"https://www.pciconcursos.com.br/concursos/{region}" if region else "https://www.pciconcursos.com.br/concursos/"

    try:
        resp = await client.get(url)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")

        candidates: list[dict] = []
        maybe_varios: list[dict] = []

        for row in soup.select(".ca"):
            link_tag = row.find("a", href=True)
            if not link_tag:
                continue
            href = link_tag["href"]
            if not href.startswith("http"):
                href = "https://www.pciconcursos.com.br" + href

            row_text = row.get_text(" | ", strip=True)
            # Extract UF if present in .cc or text
            cc = row.select_one(".cc")
            row_uf = cc.get_text(strip=True) if cc else ""
            cd = row.select_one(".cd")
            details = cd.get_text(" | ", strip=True) if cd else row_text
            ce = row.select_one(".ce")
            deadline = ce.get_text(strip=True) if ce else ""
            org = link_tag.get_text(strip=True)

            if (uf or city) and not matches_location(f"{org} {row_uf} {row_text}", city, uf):
                continue

            matched = find_matched_terms(row_text, variants)
            item = {
                "org": org,
                "uf": row_uf[:2] if len(row_uf) <= 4 else uf.upper(),
                "details": details,
                "deadline": deadline,
                "href": href,
                "row_text": row_text,
                "matched": matched,
            }
            if matched:
                candidates.append(item)
            elif "varios cargos" in normalize_text(row_text) and ("prefeitura" in normalize_text(org) or city):
                maybe_varios.append(item)

        # Inspect top 'Vários Cargos' prefeitura pages when filtered or when few direct matches exist
        inspect_pool = maybe_varios[:6] if len(candidates) < limit else []
        if inspect_pool:
            detail_tasks = [client.get(item["href"]) for item in inspect_pool]
            detail_resps = await asyncio.gather(*detail_tasks, return_exceptions=True)
            for item, dresp in zip(inspect_pool, detail_resps):
                if isinstance(dresp, Exception) or dresp.status_code != 200:
                    continue
                dsoup = BeautifulSoup(dresp.text, "lxml")
                article = dsoup.select_one("#noticia, article, main")
                body_text = article.get_text(" ", strip=True) if article else dresp.text
                d_matched = find_matched_terms(body_text, variants)
                if d_matched:
                    item["matched"] = d_matched
                    candidates.append(item)

        results: list[JobResult] = []
        for item in candidates[:limit]:
            salary_m = re.search(r"R\$\s*[\d\.,]+", item["row_text"])
            results.append(
                JobResult(
                    id=make_job_id(source, item["href"], item["org"]),
                    title=f"{item['org']} — {', '.join(item['matched'][:3])}",
                    company_or_org=item["org"],
                    location=item["uf"] or "Brasil",
                    uf=item["uf"],
                    salary=salary_m.group(0) if salary_m else "",
                    published_at=f"Até {item['deadline']}" if item["deadline"] else "Aberto / Previsto",
                    source=source,
                    category="concursos",
                    contract_type="Concurso / PSS",
                    url=item["href"],
                    snippet=item["details"][:260],
                    matched_terms=item["matched"],
                )
            )

        elapsed = int((time.perf_counter() - t0) * 1000)
        return results, SourceStatus(
            source=source, category="concursos", ok=True, count=len(results), elapsed_ms=elapsed
        )
    except Exception as exc:
        elapsed = int((time.perf_counter() - t0) * 1000)
        return [], SourceStatus(
            source=source, category="concursos", ok=False, elapsed_ms=elapsed, error=str(exc)
        )


async def search_concursos_no_brasil(
    client: httpx.AsyncClient,
    variants: list[str],
    city: str,
    uf: str,
    limit: int = 20,
) -> tuple[list[JobResult], SourceStatus]:
    t0 = time.perf_counter()
    source = "Concursos no Brasil"
    uf_slug = uf.lower().strip()
    url = f"https://concursosnobrasil.com/concursos/{uf_slug}/" if uf_slug else "https://concursosnobrasil.com/concursos/"

    try:
        resp = await client.get(url)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "lxml")

        rows_to_check: list[tuple[str, str, str]] = []
        for tr in soup.select("table tr"):
            a = tr.find("a", href=True)
            if not a:
                continue
            org = a.get_text(strip=True)
            href = a["href"]
            row_txt = tr.get_text(" | ", strip=True)
            if city and not matches_location(f"{org} {row_txt}", city, uf):
                continue
            rows_to_check.append((org, href, row_txt))

        results: list[JobResult] = []
        # Check direct text matches first; inspect up to 6 prefeitura notices if city/uf targeted
        prefeitura_inspect: list[tuple[str, str, str]] = []
        for org, href, row_txt in rows_to_check:
            matched = find_matched_terms(f"{org} {row_txt}", variants)
            if matched:
                results.append(
                    JobResult(
                        id=make_job_id(source, href, org),
                        title=f"{org} — {', '.join(matched[:3])}",
                        company_or_org=org,
                        location=uf.upper() or "Brasil",
                        uf=uf.upper(),
                        published_at="Aberto",
                        source=source,
                        category="concursos",
                        contract_type="Concurso / PSS",
                        url=href,
                        snippet=row_txt[:220],
                        matched_terms=matched,
                    )
                )
            elif ("prefeitura" in normalize_text(org) or city) and len(prefeitura_inspect) < 6:
                prefeitura_inspect.append((org, href, row_txt))

        if prefeitura_inspect and len(results) < limit:
            detail_resps = await asyncio.gather(
                *[client.get(h) for _, h, _ in prefeitura_inspect],
                return_exceptions=True,
            )
            for (org, href, row_txt), dresp in zip(prefeitura_inspect, detail_resps):
                if isinstance(dresp, Exception) or dresp.status_code != 200:
                    continue
                dsoup = BeautifulSoup(dresp.text, "lxml")
                content = dsoup.select_one("article, .entry-content, main")
                txt = content.get_text(" ", strip=True) if content else dresp.text
                matched = find_matched_terms(txt, variants)
                if matched:
                    results.append(
                        JobResult(
                            id=make_job_id(source, href, org),
                            title=f"{org} — {', '.join(matched[:3])}",
                            company_or_org=org,
                            location=uf.upper() or "Brasil",
                            uf=uf.upper(),
                            published_at="Edital ativo",
                            source=source,
                            category="concursos",
                            contract_type="Concurso / PSS",
                            url=href,
                            snippet=f"{row_txt} — Encontrado no edital: {', '.join(matched[:4])}",
                            matched_terms=matched,
                        )
                    )

        elapsed = int((time.perf_counter() - t0) * 1000)
        return results[:limit], SourceStatus(
            source=source, category="concursos", ok=True, count=len(results[:limit]), elapsed_ms=elapsed
        )
    except Exception as exc:
        elapsed = int((time.perf_counter() - t0) * 1000)
        return [], SourceStatus(
            source=source, category="concursos", ok=False, elapsed_ms=elapsed, error=str(exc)
        )
