from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import time
import httpx

from app.connectors import make_job_id, matches_location
from app.models import JobResult, SourceStatus
from app.terms import find_matched_terms, normalize_text

# Domain keywords that indicate outsourced school meal / kitchen staffing contracts on PNCP
_TENDER_DOMAIN_KEYWORDS = [
    "alimentacao escolar",
    "merenda",
    "merendeira",
    "merendeiro",
    "manipulador de alimentos",
    "manipulacao de alimentos",
    "cozinheiro",
    "cozinha escolar",
    "preparo de refeicoes",
    "nutricao escolar",
]


async def search_pncp(
    client: httpx.AsyncClient,
    variants: list[str],
    city: str,
    uf: str,
    limit: int = 20,
) -> tuple[list[JobResult], SourceStatus]:
    """Search PNCP public tenders for school meals / kitchen outsourcing contracts."""
    t0 = time.perf_counter()
    source = "PNCP (Licitações / Terceirização)"
    today = datetime.now()
    start = (today - timedelta(days=30)).strftime("%Y%m%d")
    end = today.strftime("%Y%m%d")

    base_url = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
    # Modalidade 6 = Pregão Eletrônico, 8 = Dispensa de Licitação
    modalities = [6, 8]
    all_keywords = list({*variants, *_TENDER_DOMAIN_KEYWORDS})

    async def fetch_page(mod: int, page: int) -> list[dict]:
        params = {
            "dataInicial": start,
            "dataFinal": end,
            "codigoModalidadeContratacao": mod,
            "pagina": page,
            "tamanhoPagina": 50,
        }
        if uf:
            params["uf"] = uf.upper().strip()
        r = await client.get(base_url, params=params)
        if r.status_code != 200:
            return []
        return r.json().get("data", [])

    try:
        tasks = [fetch_page(m, 1) for m in modalities]
        pages = await asyncio.gather(*tasks, return_exceptions=True)

        results: list[JobResult] = []
        seen_ids: set[str] = set()

        for page_data in pages:
            if isinstance(page_data, Exception):
                continue
            for item in page_data:
                obj = item.get("objetoCompra") or ""
                unidade = item.get("unidadeOrgao") or {}
                org = (item.get("orgaoEntidade") or {}).get("razaoSocial", "")
                mun = unidade.get("municipioNome", "")
                item_uf = unidade.get("ufSigla", "")

                if city and not matches_location(f"{mun} {org} {obj}", city, item_uf or uf):
                    continue

                matched_variants = find_matched_terms(obj, variants)
                norm_obj = normalize_text(obj)
                domain_hits = [kw for kw in _TENDER_DOMAIN_KEYWORDS if kw in norm_obj]

                if not matched_variants and not domain_hits:
                    continue

                cnpj = (item.get("orgaoEntidade") or {}).get("cnpj", "")
                ano = item.get("anoCompra", "")
                seq = item.get("sequencialCompra", "")
                link = (
                    f"https://pncp.gov.br/app/editais/{cnpj}/{ano}/{seq}"
                    if cnpj and ano and seq
                    else (item.get("linkSistemaOrigem") or "https://pncp.gov.br/app/editais")
                )
                jid = make_job_id(source, link, obj[:80])
                if jid in seen_ids:
                    continue
                seen_ids.add(jid)

                valor = item.get("valorTotalEstimado")
                valor_str = f"Est. R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") if valor else ""
                pub_date = (item.get("dataPublicacaoPncp") or "")[:10]

                results.append(
                    JobResult(
                        id=jid,
                        title=f"Edital/Contrato Alimentação — {mun or org} ({item_uf})",
                        company_or_org=org,
                        location=f"{mun} - {item_uf}".strip(" -"),
                        uf=item_uf,
                        salary=valor_str,
                        published_at=pub_date,
                        source=source,
                        category="contratos_diarios",
                        contract_type="Licitação PNCP (Terceirização)",
                        url=link,
                        snippet=obj[:280],
                        matched_terms=matched_variants or domain_hits[:3],
                    )
                )
                if len(results) >= limit:
                    break

        elapsed = int((time.perf_counter() - t0) * 1000)
        return results, SourceStatus(
            source=source, category="contratos_diarios", ok=True, count=len(results), elapsed_ms=elapsed
        )
    except Exception as exc:
        elapsed = int((time.perf_counter() - t0) * 1000)
        return [], SourceStatus(
            source=source, category="contratos_diarios", ok=False, elapsed_ms=elapsed, error=str(exc)
        )
