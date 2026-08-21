"""
main.py — FastAPI application entry point.

Responsibilities:
  - Create and configure the FastAPI app.
  - Register middleware (CORS for browser → backend communication).
  - Mount the frontend static files.
  - Include API routes.
  - Initialise the database on startup.
  - Provide a root redirect to the frontend.
"""

import logging
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import settings
from backend.database import init_db
from backend.routes.meetings import router

# ─── Logging ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger(__name__)

# ─── App ──────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Meeting Summarizer",
    description="Turn meeting recordings into structured, actionable intelligence.",
    version="1.0.0",
)

# ─── CORS ─────────────────────────────────────────────────────────────────────
# Allows the browser (served on any port during development) to call the API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],      # Restricted to same-origin in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Startup ──────────────────────────────────────────────────────────────────
@app.on_event("startup")
async def on_startup():
    """Initialise the database and log a startup banner."""
    init_db()
    logger.info("=" * 60)
    logger.info("  Meeting Summarizer — Started")
    logger.info("  Whisper model : %s", settings.whisper_model)
    logger.info("  LLM model     : %s", settings.llm_model)
    logger.info("  Max file size : %d MB", settings.max_file_size_mb)
    logger.info("=" * 60)

# ─── API routes ───────────────────────────────────────────────────────────────
app.include_router(router, prefix="/api")

# ─── Frontend static files ────────────────────────────────────────────────────
FRONTEND_DIR = Path(__file__).parent.parent / "frontend"

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

    @app.get("/", include_in_schema=False)
    async def serve_frontend():
        """Serve the frontend index.html at the root path."""
        return FileResponse(FRONTEND_DIR / "index.html")
else:
    @app.get("/", include_in_schema=False)
    async def root():
        return {"message": "Meeting Summarizer API", "docs": "/docs"}
