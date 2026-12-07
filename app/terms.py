from __future__ import annotations

import re
import unicodedata
import urllib.parse

from app.models import QuickSearchLink

PRESETS = [
    {
        "id": "alimentacao_escolar",
        "name": "Alimentação Escolar & Merenda (Editais e Terceirizadas)",
        "description": (
            "Nomenclaturas neutras usadas em editais de concursos públicos, PSS e "
            "contratos terceirizados de merenda e cozinha escolar."
        ),
        "terms": [
            "Merendeiro(a)",
            "Auxiliar de Alimentação Escolar",
            "Manipulador de Alimentos",
            "Cozinheiro(a) Escolar",
        ],
    },
    {
        "id": "apoio_escolar_servicos",
        "name": "Apoio Escolar & Serviços Gerais",
        "description": "Cargos correlatos frequentemente presentes nos mesmos editais.",
        "terms": [
            "Auxiliar de Serviços Gerais",
            "Agente de Serviços Escolares",
            "Auxiliar de Cozinha",
            "Servente Escolar",
        ],
    },
]

# Known gender-neutral patterns and domain synonyms in Brazilian public tenders
_NEUTRAL_EXPANSIONS: dict[str, list[str]] = {
    "merendeiro(a)": ["Merendeiro", "Merendeira", "Merendeiro(a)", "Merendeiro/a"],
    "merendeiro": ["Merendeiro", "Merendeira"],
    "merendeira": ["Merendeira", "Merendeiro"],
    "cozinheiro(a) escolar": [
        "Cozinheiro Escolar",
        "Cozinheira Escolar",
        "Cozinheiro(a) Escolar",
        "Cozinheiro",
        "Cozinheira",
    ],
    "cozinheiro escolar": ["Cozinheiro Escolar", "Cozinheira Escolar"],
    "cozinheira escolar": ["Cozinheira Escolar", "Cozinheiro Escolar"],
    "auxiliar de alimentacao escolar": [
        "Auxiliar de Alimentação Escolar",
        "Agente de Alimentação Escolar",
        "Auxiliar de Alimentação",
        "Auxiliar de Merenda",
    ],
    "manipulador de alimentos": [
        "Manipulador de Alimentos",
        "Manipuladora de Alimentos",
        "Manipulador(a) de Alimentos",
        "Manipulação de Alimentos",
    ],
    "manipulador(a) de alimentos": [
        "Manipulador de Alimentos",
        "Manipuladora de Alimentos",
        "Manipulador(a) de Alimentos",
    ],
}

BRAZIL_UFS = [
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS",
    "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC",
    "SP", "SE", "TO",
]


def normalize_text(text: str) -> str:
    """Lowercase and strip accents for resilient matching."""
    nfkd = unicodedata.normalize("NFKD", text or "")
    stripped = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", stripped).strip().lower()


def _expand_parenthetical_gender(term: str) -> list[str]:
    """Expand forms like 'Cozinheiro(a) Escolar' into masculine/feminine forms."""
    out: list[str] = [term.strip()]
    if "(a)" in term.lower() or "(o)" in term.lower():
        # Replace word(a) -> word (masc) and word[:-1]+a (fem) when ending in o(a)
        masc = re.sub(r"\(a\)|\(o\)", "", term, flags=re.IGNORECASE)
        fem = re.sub(r"o\(a\)", "a", term, flags=re.IGNORECASE)
        fem = re.sub(r"\(a\)", "a", fem, flags=re.IGNORECASE)
        slash = re.sub(r"\(a\)", "/a", term, flags=re.IGNORECASE)
        out.extend([masc, fem, slash])
    return out


def expand_terms(terms: list[str], include_gender_variants: bool = True) -> list[str]:
    """Return deduplicated list of search variants preserving original order."""
    seen: set[str] = set()
    expanded: list[str] = []

    def add_variant(v: str) -> None:
        clean = re.sub(r"\s+", " ", v).strip()
        key = normalize_text(clean)
        if clean and key not in seen:
            seen.add(key)
            expanded.append(clean)

    for raw in terms:
        clean = raw.strip()
        if not clean:
            continue
        add_variant(clean)
        if not include_gender_variants:
            continue
        for v in _expand_parenthetical_gender(clean):
            add_variant(v)
        norm = normalize_text(clean)
        for v in _NEUTRAL_EXPANSIONS.get(norm, []):
            add_variant(v)

    return expanded


def find_matched_terms(text: str, variants: list[str]) -> list[str]:
    """Find all variants present in text (accent-insensitive)."""
    norm_text = normalize_text(text)
    if not norm_text:
        return []
    matches: list[str] = []
    seen: set[str] = set()
    for variant in variants:
        vnorm = normalize_text(variant)
        if not vnorm or vnorm in seen:
            continue
        if vnorm in norm_text:
            seen.add(vnorm)
            matches.append(variant)
    return matches


def build_quick_links(
    terms: list[str],
    variants: list[str],
    city: str,
    uf: str,
) -> list[QuickSearchLink]:
    """Generate 1-click advanced search links across Google, PDFs, Telegram, WhatsApp, and portals."""
    loc = " ".join(p for p in [city.strip(), uf.strip()] if p).strip()
    short_terms = [t.replace("(a)", "").strip() for t in terms[:4] if t.strip()]
    or_block = " OR ".join(f'"{t}"' for t in short_terms) if short_terms else '"Merendeiro"'
    first_term = short_terms[0] if short_terms else "Merendeira"

    def g_url(query: str) -> str:
        return "https://www.google.com/search?" + urllib.parse.urlencode({"q": query})

    links = [
        QuickSearchLink(
            label="Editais em PDF (Google)",
            channel="PDF / Editais",
            description="Busca direta por editais oficiais e anexos de cargos em PDF.",
            url=g_url(f"({or_block}) edital 2026 filetype:pdf {loc}".strip()),
        ),
        QuickSearchLink(
            label="Telegram (Canais Públicos)",
            channel="Telegram",
            description="Busca postagens em canais públicos do Telegram (t.me/s/).",
            url=g_url(f"site:t.me/s ({or_block}) {loc}".strip()),
        ),
        QuickSearchLink(
            label="Grupos WhatsApp de Vagas",
            channel="WhatsApp",
            description="Localiza convites e divulgações públicas de grupos de vagas no WhatsApp.",
            url=g_url(f'(site:chat.whatsapp.com OR "grupo whatsapp" vagas) ({or_block}) {loc}'.strip()),
        ),
        QuickSearchLink(
            label="Gupy (Empresas Terceirizadas)",
            channel="Gupy",
            description="Vagas corporativas e terceirizadas hospedadas na plataforma Gupy.",
            url=g_url(f"site:gupy.io ({or_block}) {loc}".strip()),
        ),
        QuickSearchLink(
            label="Indeed Brasil",
            channel="Indeed",
            description="Busca direta no Indeed com os termos selecionados e localização.",
            url="https://br.indeed.com/jobs?" + urllib.parse.urlencode({"q": first_term, "l": loc}),
        ),
        QuickSearchLink(
            label="Trabalha Brasil",
            channel="Trabalha Brasil",
            description="Busca no portal Trabalha Brasil por vagas operacionais e escolares.",
            url=f"https://www.trabalhabrasil.com.br/vagas-empregos/{urllib.parse.quote(first_term.lower().replace(' ', '-'))}",
        ),
        QuickSearchLink(
            label="Querido Diário (Diários Oficiais)",
            channel="Diários Oficiais",
            description="Busca nomeações, contratos e processos seletivos em Diários Oficiais municipais.",
            url="https://queridodiario.ok.org.br/pesquisa?" + urllib.parse.urlencode({"querystring": f'"{first_term}" {loc}'.strip()}),
        ),
        QuickSearchLink(
            label="PNCP (Contratos & Terceirização)",
            channel="PNCP",
            description="Licitações de alimentação escolar e fornecimento de mão de obra no PNCP.",
            url="https://pncp.gov.br/app/editais?" + urllib.parse.urlencode({"q": f"alimentacao escolar {loc}".strip()}),
        ),
    ]
    return links
