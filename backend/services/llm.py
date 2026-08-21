"""
llm.py — Meeting intelligence service using GPT-4o-mini.

Responsibility: take a real transcript and return structured meeting intelligence.

The prompt is the most important piece of this service.
It instructs the model to:
  - Only use information present in the transcript.
  - Distinguish discussion topics from confirmed decisions.
  - Never hallucinate owners, deadlines, or decisions.
  - Return a strict JSON object matching our schema.
"""

import json
import logging
from typing import Any

from openai import OpenAI, APIError, APITimeoutError, RateLimitError

from backend.config import settings
from backend.models.schemas import ActionItem, MeetingIntelligence

logger = logging.getLogger(__name__)

_client = OpenAI(api_key=settings.openai_api_key)

# ─── Prompt ───────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are an expert meeting analyst. Your job is to analyse a \
meeting transcript and extract structured intelligence from it.

STRICT RULES — you MUST follow these:
1. Only use information explicitly present in the transcript.
2. Do NOT hallucinate names, owners, deadlines, or decisions.
3. Distinguish between topics that were DISCUSSED and decisions that were \
CONFIRMED. Only list something as a decision if the transcript shows it was \
agreed upon.
4. For action items, only assign an owner if a specific person is named in the \
transcript. Otherwise use "Not specified".
5. Only set a deadline if a specific date/time was mentioned. Otherwise use \
"Not specified".
6. For priority, infer High/Medium/Low only when clearly indicated by urgency \
language. Otherwise use "Not specified".
7. Keep the summary concise (3–5 sentences maximum).
8. Return ONLY valid JSON — no markdown, no explanation, just the JSON object.

OUTPUT FORMAT (return exactly this JSON structure):
{
  "summary": "string — 3-5 sentence concise summary of the meeting",
  "key_points": ["string — topic discussed", "..."],
  "decisions": ["string — confirmed decision", "..."],
  "action_items": [
    {
      "task": "string — what must be done",
      "owner": "string — person responsible, or Not specified",
      "deadline": "string — when it must be done, or Not specified",
      "priority": "string — High | Medium | Low | Not specified"
    }
  ]
}"""

USER_PROMPT_TEMPLATE = """Below is the transcript of a meeting. Analyse it and \
return the structured JSON as instructed.

TRANSCRIPT:
\"\"\"
{transcript}
\"\"\"

Remember: return ONLY valid JSON. Do not add any text outside the JSON object."""


# ─── Main function ─────────────────────────────────────────────────────────────

async def analyse_meeting(transcript: str) -> MeetingIntelligence:
    """
    Send the transcript to GPT-4o-mini and return validated MeetingIntelligence.

    Args:
        transcript: The full meeting transcript from Whisper.

    Returns:
        A validated MeetingIntelligence object.

    Raises:
        RuntimeError: If the LLM call fails or the response cannot be parsed.
    """
    user_prompt = USER_PROMPT_TEMPLATE.format(transcript=transcript)

    logger.info(
        "Sending transcript to LLM: model=%s transcript_length=%d chars",
        settings.llm_model,
        len(transcript),
    )

    try:
        response = _client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user",   "content": user_prompt},
            ],
            response_format={"type": "json_object"},  # enforces JSON output
            temperature=0.2,  # low temperature = more consistent, factual output
            max_tokens=2000,
        )

        raw_content = response.choices[0].message.content
        logger.info("LLM response received (%d chars)", len(raw_content or ""))

        return _parse_and_validate(raw_content)

    except (APIError, APITimeoutError, RateLimitError) as exc:
        logger.error("LLM API error: %s", exc)
        raise RuntimeError(f"Meeting analysis failed: {exc}") from exc


# ─── Response validation ───────────────────────────────────────────────────────

def _parse_and_validate(raw: str | None) -> MeetingIntelligence:
    """
    Parse the LLM JSON response and validate it against our schema.

    Handles:
      - None / empty response
      - Invalid JSON
      - Missing fields (applies safe defaults)
      - Unexpected field types
    """
    if not raw or not raw.strip():
        logger.warning("LLM returned empty response — using minimal fallback")
        return _fallback_intelligence("LLM returned an empty response.")

    try:
        data: dict[str, Any] = json.loads(raw)
    except json.JSONDecodeError as exc:
        logger.warning("LLM response is not valid JSON: %s — raw: %.200s", exc, raw)
        return _fallback_intelligence("Could not parse meeting analysis response.")

    # Validate and coerce each field with safe defaults
    summary = _safe_str(data.get("summary"), "Summary not available.")
    key_points = _safe_list_of_str(data.get("key_points"))
    decisions = _safe_list_of_str(data.get("decisions"))
    action_items = _safe_action_items(data.get("action_items"))

    return MeetingIntelligence(
        summary=summary,
        key_points=key_points,
        decisions=decisions,
        action_items=action_items,
    )


def _fallback_intelligence(reason: str) -> MeetingIntelligence:
    """Return a minimal valid MeetingIntelligence when parsing fails."""
    return MeetingIntelligence(
        summary=reason,
        key_points=[],
        decisions=[],
        action_items=[],
    )


def _safe_str(value: Any, default: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return default


def _safe_list_of_str(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _safe_action_items(value: Any) -> list[ActionItem]:
    if not isinstance(value, list):
        return []

    items: list[ActionItem] = []
    for raw_item in value:
        if not isinstance(raw_item, dict):
            continue
        task = _safe_str(raw_item.get("task"), "")
        if not task:
            continue  # skip items with no task description
        items.append(
            ActionItem(
                task=task,
                owner=_safe_str(raw_item.get("owner"), "Not specified"),
                deadline=_safe_str(raw_item.get("deadline"), "Not specified"),
                priority=_safe_str(raw_item.get("priority"), "Not specified"),
            )
        )
    return items
