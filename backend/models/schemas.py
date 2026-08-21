"""
schemas.py — Pydantic models that define the data contract for the API.

These schemas serve three purposes:
  1. Validate data going into the system (request bodies).
  2. Validate and shape data coming out (response bodies).
  3. Document the API automatically via FastAPI's /docs endpoint.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


# ─── Action Item ──────────────────────────────────────────────────────────────

class ActionItem(BaseModel):
    """A single actionable task extracted from the meeting transcript."""

    task: str = Field(..., description="What needs to be done.")
    owner: str = Field(
        default="Not specified",
        description="Who is responsible. 'Not specified' if unknown.",
    )
    deadline: str = Field(
        default="Not specified",
        description="When it must be done. 'Not specified' if unknown.",
    )
    priority: str = Field(
        default="Not specified",
        description="High / Medium / Low / Not specified.",
    )


# ─── Meeting Intelligence (LLM output) ───────────────────────────────────────

class MeetingIntelligence(BaseModel):
    """Structured meeting analysis produced by the LLM."""

    summary: str = Field(..., description="Concise summary of the meeting.")
    key_points: list[str] = Field(
        default_factory=list,
        description="Main topics discussed (not decisions).",
    )
    decisions: list[str] = Field(
        default_factory=list,
        description="Confirmed decisions made during the meeting.",
    )
    action_items: list[ActionItem] = Field(
        default_factory=list,
        description="Actionable tasks extracted from the meeting.",
    )


# ─── API Response Models ───────────────────────────────────────────────────────

class MeetingResponse(BaseModel):
    """Full response returned to the frontend after processing."""

    id: int
    filename: str
    transcript: str
    intelligence: MeetingIntelligence
    created_at: datetime

    model_config = {"from_attributes": True}


class MeetingListItem(BaseModel):
    """Lightweight item used in the meeting history list."""

    id: int
    filename: str
    summary: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ─── Error Response ────────────────────────────────────────────────────────────

class ErrorResponse(BaseModel):
    """Standard error envelope returned on failures."""

    error: str
    detail: Optional[str] = None
