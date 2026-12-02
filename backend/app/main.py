"""REST API for Argument Cartographer."""
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from . import storage
from .llm import DEFAULT_MODEL, get_llm
from .models import AnalyzeRequest, Stored, Summary
from .pipeline import analyze
from .samples import SAMPLES

ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")

app = FastAPI(title="Argument Cartographer", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["*"], allow_headers=["*"])


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/capabilities")
def capabilities():
    """Lets the UI know whether LLM mode is available. The API key itself is never exposed."""
    return {"llm": get_llm() is not None, "model": os.getenv("ARGUMENT_MODEL", DEFAULT_MODEL)}


@app.get("/api/samples")
def samples():
    return SAMPLES


# A plain `def` endpoint runs in a worker thread, so slow LLM calls do not block other requests.
@app.post("/api/analyses", response_model=Stored, status_code=201)
def create_analysis(request: AnalyzeRequest):
    llm = None
    if request.mode in ("auto", "llm"):
        llm = get_llm()
        if request.mode == "llm" and llm is None:
            raise HTTPException(400, "LLM mode needs ANTHROPIC_API_KEY to be set on the backend.")
    try:
        result = analyze(request.text, request.title, llm)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return storage.create(result)


@app.get("/api/analyses", response_model=list[Summary])
def list_analyses():
    return storage.list_all()


@app.get("/api/analyses/{analysis_id}", response_model=Stored)
def get_analysis(analysis_id: int):
    found = storage.get(analysis_id)
    if not found:
        raise HTTPException(404, "analysis not found")
    return found


@app.delete("/api/analyses/{analysis_id}", status_code=204)
def delete_analysis(analysis_id: int):
    if not storage.delete(analysis_id):
        raise HTTPException(404, "analysis not found")
