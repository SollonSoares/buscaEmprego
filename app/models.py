from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


SourceCategory = Literal[
    "concursos",
    "contratos_diarios",
    "portais_clt",
    "web_telegram_wpp",
]


class SearchRequest(BaseModel):
    terms: list[str] = Field(
        default_factory=lambda: [
            "Merendeiro(a)",
            "Auxiliar de Alimentação Escolar",
            "Manipulador de Alimentos",
            "Cozinheiro(a) Escolar",
        ]
    )
    city: str = ""
    uf: str = ""
    categories: list[SourceCategory] = Field(
        default_factory=lambda: [
            "concursos",
            "contratos_diarios",
            "portais_clt",
            "web_telegram_wpp",
        ]
    )
    telegram_channels: list[str] = Field(
        default_factory=lambda: [
            "pciconcursos",
            "concursos_brasil",
            "vagasempregosbrasil",
        ]
    )
    include_gender_variants: bool = True
    max_per_source: int = Field(default=25, ge=5, le=80)


class JobResult(BaseModel):
    id: str
    title: str
    company_or_org: str = ""
    location: str = ""
    uf: str = ""
    salary: str = ""
    published_at: str = ""
    source: str
    category: SourceCategory
    contract_type: str = ""  # e.g. "Concurso / PSS", "CLT / Terceirizada", "Licitação PNCP", "Telegram / Web"
    url: str
    snippet: str = ""
    matched_terms: list[str] = Field(default_factory=list)
    score: float = 0.0


class SourceStatus(BaseModel):
    source: str
    category: SourceCategory
    ok: bool
    count: int = 0
    elapsed_ms: int = 0
    error: str = ""


class QuickSearchLink(BaseModel):
    label: str
    channel: str
    description: str
    url: str


class SearchResponse(BaseModel):
    query_terms: list[str]
    expanded_variants: list[str]
    city: str
    uf: str
    total: int
    results: list[JobResult]
    sources: list[SourceStatus]
    quick_links: list[QuickSearchLink]


class SavedJob(BaseModel):
    id: str
    title: str
    company_or_org: str = ""
    location: str = ""
    uf: str = ""
    salary: str = ""
    published_at: str = ""
    source: str
    category: str
    contract_type: str = ""
    url: str
    snippet: str = ""
    matched_terms: list[str] = Field(default_factory=list)
    status: Literal["Salva", "Candidatado(a)", "Entrevista", "Arquivada"] = "Salva"
    notes: str = ""
    saved_at: str = ""
