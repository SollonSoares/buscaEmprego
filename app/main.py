from __future__ import annotations

import csv
import io
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.engine import run_search
from app.models import SavedJob, SearchRequest, SearchResponse
from app.storage import delete_saved_job, get_search_history, list_saved_jobs, upsert_saved_job
from app.terms import BRAZIL_UFS, PRESETS

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="BuscaEmprego — Radar de Editais & Vagas", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/api/presets")
async def get_presets() -> dict:
    return {"presets": PRESETS, "ufs": BRAZIL_UFS}


@app.post("/api/search", response_model=SearchResponse)
async def api_search(req: SearchRequest) -> SearchResponse:
    return await run_search(req)


@app.get("/api/saved", response_model=list[SavedJob])
async def api_list_saved() -> list[SavedJob]:
    return list_saved_jobs()


@app.post("/api/saved", response_model=SavedJob)
async def api_save_job(job: SavedJob) -> SavedJob:
    return upsert_saved_job(job)


@app.delete("/api/saved/{job_id}")
async def api_delete_saved(job_id: str) -> dict:
    ok = delete_saved_job(job_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Vaga não encontrada")
    return {"deleted": True}


@app.get("/api/history")
async def api_history() -> list[dict]:
    return get_search_history()


@app.get("/api/saved/export.csv")
async def api_export_saved_csv() -> StreamingResponse:
    jobs = list_saved_jobs()
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["Status", "Cargo/Título", "Órgão/Empresa", "Local", "UF", "Salário", "Fonte", "Tipo", "Data", "Notas", "Link"])
    for j in jobs:
        writer.writerow([
            j.status, j.title, j.company_or_org, j.location, j.uf,
            j.salary, j.source, j.contract_type, j.published_at, j.notes, j.url,
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue().encode("utf-8-sig")]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="vagas_salvas.csv"'},
    )
