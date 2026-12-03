"""FastAPI application entry point.

Run:  uvicorn app.main:app --reload
App:  http://localhost:8000/        (built frontend, if frontend/dist exists)
Docs: http://localhost:8000/docs
"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import DEFAULT_JWT_SECRET, get_settings
from app.database import init_db
from app.routers import auth, candidates, companies, jobs, misc
from app.services.embeddings import get_embedder
from app.services.llm import LLMError, get_llm

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    if settings.jwt_secret == DEFAULT_JWT_SECRET:
        logging.getLogger("app").warning("JWT_SECRET is the development default - set it in .env for production")
    logging.getLogger("app").info("LLM: %s | embeddings: %s", get_llm().name, get_embedder().name)
    yield


app = FastAPI(
    lifespan=lifespan,
    title=settings.app_name,
    version="1.0.0",
    description="Two-sided RAG + LLM matching: companies shortlist candidates, candidates shortlist companies.",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(LLMError)
def llm_error_handler(request: Request, exc: LLMError):
    return JSONResponse(status_code=502, content={"detail": f"LLM error: {exc}"})


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "llm": get_llm().name, "embeddings": get_embedder().name}


app.include_router(auth.router)
app.include_router(candidates.router)
app.include_router(companies.router)
app.include_router(jobs.router)
app.include_router(misc.router)


# --- Frontend (production build) ---------------------------------------------
# `cd frontend && npm run build` produces frontend/dist; it is served at "/".
# The SPA uses hash routing (/#/...), so it never collides with API paths.
FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if (FRONTEND_DIST / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def frontend_index():
        return FileResponse(FRONTEND_DIST / "index.html")
