from __future__ import annotations

import asyncio
from datetime import datetime
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.engine import run_search
from app.models import SearchRequest
from app.terms import BRAZIL_UFS, PRESETS


async def build_static_site(out_dir: Path) -> None:
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "data").mkdir(parents=True, exist_ok=True)

    # Copy frontend assets and adapt asset paths for subpath hosting (GitHub Pages)
    static_dir = ROOT / "static"
    for fname in ("styles.css", "app.js"):
        shutil.copy2(static_dir / fname, out_dir / fname)

    html = (static_dir / "index.html").read_text(encoding="utf-8")
    html = html.replace('href="/static/styles.css"', 'href="./styles.css"')
    html = html.replace('src="/static/app.js"', 'src="./app.js"')
    (out_dir / "index.html").write_text(html, encoding="utf-8")

    # Run live searches for DF and Brazil
    df_resp, br_resp = await asyncio.gather(
        run_search(SearchRequest(uf="DF", max_per_source=30)),
        run_search(SearchRequest(uf="", max_per_source=30)),
    )

    merged: list[dict] = []
    seen_ids: set[str] = set()
    for item in [*df_resp.results, *br_resp.results]:
        if item.id in seen_ids:
            continue
        seen_ids.add(item.id)
        merged.append(item.model_dump())

    payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "presets": PRESETS,
        "ufs": BRAZIL_UFS,
        "expanded_variants": br_resp.expanded_variants,
        "sources": [
            *[s.model_dump() for s in df_resp.sources],
        ],
        "results": merged,
    }

    (out_dir / "data" / "latest.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Static site built at {out_dir} with {len(merged)} jobs.")


if __name__ == "__main__":
    asyncio.run(build_static_site(ROOT / "dist"))
