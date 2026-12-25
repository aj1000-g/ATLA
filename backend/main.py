"""
ALTA Backend - FastAPI Server Entrypoint
Run from project root:
    python -m uvicorn main:app --app-dir backend --reload --port 8000
Interactive API docs:
    http://127.0.0.1:8000/docs
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from database import db_session, init_db
from routes import ai, auth, certificates, code_runner, gamification, problems
import supabase_store


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if settings.supabase_enabled:
        try:
            with db_session() as conn:
                res = supabase_store.hydrate_sqlite_from_supabase(conn)
            print("[ALTA Cloud DB] Hydrated from Supabase PostgreSQL:", res.get("counts"))
        except Exception as exc:
            print(f"[ALTA Cloud DB WARN] Could not hydrate from Supabase at startup: {exc}")
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Backend API for ALTA (AI-Powered Logic & Thinking Academy): "
        "Auth, Socratic AI Diagnostics (Gemini), Atomic Task Validation, "
        "Isolated Code Execution (Judge0), Gamification, and SHA-256 Certificates."
    ),
    lifespan=lifespan,
)

# Allow local frontend (including opening index.html directly via file://)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register modular route groups
app.include_router(auth.router)
app.include_router(problems.router)
app.include_router(ai.router)
app.include_router(code_runner.router)
app.include_router(gamification.router)
app.include_router(certificates.router)


@app.get("/", tags=["Health"])
def root():
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/api/health",
    }


@app.get("/api/health", tags=["Health"])
def health():
    return {
        "status": "ok",
        "environment": settings.ENVIRONMENT,
        "services": settings.service_status(),
    }
