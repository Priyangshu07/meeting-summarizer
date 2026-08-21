"""
meetings.py — API routes for meeting processing and retrieval.

Endpoints:
  POST /api/meetings          — Upload audio, process, return intelligence.
  GET  /api/meetings          — List all past meetings (history panel).
  GET  /api/meetings/{id}     — Retrieve a single past meeting.
  GET  /api/health            — Health check.

The route layer handles:
  - File validation (type, size, empty)
  - Orchestrating asr → llm → storage
  - Returning consistent error responses

It does NOT contain business logic — that lives in services/.
"""

import logging
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from backend.config import settings
from backend.database import get_meeting, list_meetings, save_meeting
from backend.models.schemas import (
    ActionItem,
    ErrorResponse,
    MeetingIntelligence,
    MeetingListItem,
    MeetingResponse,
)
from backend.services.asr import transcribe_audio
from backend.services.llm import analyse_meeting

logger = logging.getLogger(__name__)
router = APIRouter()

MAX_FILE_SIZE_BYTES = settings.max_file_size_mb * 1024 * 1024


# ─── Health check ─────────────────────────────────────────────────────────────

@router.get("/health")
async def health_check():
    """Simple liveness check."""
    return {"status": "ok", "service": "meeting-summarizer"}


# ─── Process a new meeting ────────────────────────────────────────────────────

@router.post("/meetings", response_model=MeetingResponse, status_code=201)
async def process_meeting(audio: UploadFile = File(...)):
    """
    Accept an audio recording, transcribe it, analyse with LLM, persist, return.

    Steps (all real — no mocking):
      1. Validate file type and size.
      2. Read actual bytes from the uploaded file.
      3. Call Whisper ASR → real transcript.
      4. Call GPT-4o-mini → structured meeting intelligence.
      5. Persist to SQLite.
      6. Return the full result to the frontend.
    """
    # ── Step 1: Validate file extension ──────────────────────────────────────
    filename = audio.filename or "recording"
    ext = Path(filename).suffix.lower()

    if ext not in settings.allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Unsupported file type '{ext}'. "
                f"Allowed: {', '.join(settings.allowed_extensions)}"
            ),
        )

    # ── Step 2: Read the real audio bytes ─────────────────────────────────────
    try:
        audio_bytes = await audio.read()
    except Exception as exc:
        logger.error("Failed to read uploaded file: %s", exc)
        raise HTTPException(status_code=500, detail="Failed to read uploaded file.")

    # ── Step 3: Validate file size ────────────────────────────────────────────
    if len(audio_bytes) == 0:
        raise HTTPException(
            status_code=400,
            detail="The uploaded file is empty. Please upload a valid audio recording.",
        )

    if len(audio_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=(
                f"File is too large ({len(audio_bytes) // (1024*1024)} MB). "
                f"Maximum allowed: {settings.max_file_size_mb} MB."
            ),
        )

    logger.info(
        "Received audio file: name=%s size=%d bytes", filename, len(audio_bytes)
    )

    # ── Step 4: ASR — transcribe the real audio ───────────────────────────────
    try:
        transcript = await transcribe_audio(audio_bytes, filename)
    except ValueError as exc:
        # Empty or silent audio
        raise HTTPException(status_code=422, detail=str(exc))
    except RuntimeError as exc:
        # ASR API failure
        raise HTTPException(status_code=502, detail=str(exc))

    # ── Step 5: LLM — analyse the real transcript ─────────────────────────────
    try:
        intelligence: MeetingIntelligence = await analyse_meeting(transcript)
    except RuntimeError as exc:
        # LLM failure — still return transcript so the user isn't left empty-handed
        logger.error("LLM analysis failed: %s", exc)
        raise HTTPException(status_code=502, detail=str(exc))

    # ── Step 6: Persist to SQLite ─────────────────────────────────────────────
    action_items_dicts = [
        item.model_dump() for item in intelligence.action_items
    ]
    meeting_id = save_meeting(
        filename=filename,
        transcript=transcript,
        summary=intelligence.summary,
        key_points=intelligence.key_points,
        decisions=intelligence.decisions,
        action_items=action_items_dicts,
    )

    logger.info("Meeting saved: id=%d filename=%s", meeting_id, filename)

    # ── Step 7: Return full result ────────────────────────────────────────────
    return MeetingResponse(
        id=meeting_id,
        filename=filename,
        transcript=transcript,
        intelligence=intelligence,
        created_at=datetime.now(timezone.utc),
    )


# ─── Meeting history ──────────────────────────────────────────────────────────

@router.get("/meetings", response_model=list[MeetingListItem])
async def get_meetings():
    """Return the list of previously processed meetings (newest first)."""
    rows = list_meetings(limit=50)
    return [
        MeetingListItem(
            id=row["id"],
            filename=row["filename"],
            summary=row["summary"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )
        for row in rows
    ]


@router.get("/meetings/{meeting_id}", response_model=MeetingResponse)
async def get_meeting_by_id(meeting_id: int):
    """Retrieve a single past meeting by its id."""
    row = get_meeting(meeting_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Meeting not found.")

    action_items = [ActionItem(**item) for item in row["action_items"]]
    intelligence = MeetingIntelligence(
        summary=row["summary"],
        key_points=row["key_points"],
        decisions=row["decisions"],
        action_items=action_items,
    )

    return MeetingResponse(
        id=row["id"],
        filename=row["filename"],
        transcript=row["transcript"],
        intelligence=intelligence,
        created_at=datetime.fromisoformat(row["created_at"]),
    )
