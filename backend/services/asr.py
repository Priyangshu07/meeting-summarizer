"""
asr.py — Whisper ASR service.

Responsibility: receive a real audio file and return a real transcript.

Flow:
  1. Write the uploaded bytes to a temporary file (Whisper SDK requires a
     file-like object or path — not raw bytes).
  2. Call the OpenAI Whisper transcriptions.create endpoint.
  3. Return the transcript text.
  4. Clean up the temp file regardless of success or failure.

Why Whisper?
  - Industry-leading accuracy across languages.
  - Supports mp3, mp4, wav, m4a, ogg, webm, flac.
  - Same API key as the LLM — zero extra setup.
"""

import logging
import os
import tempfile
from pathlib import Path

from openai import OpenAI, APIError, APITimeoutError, RateLimitError

from backend.config import settings

logger = logging.getLogger(__name__)

# Single shared client (avoids re-creating the HTTP connection pool per call)
_client = OpenAI(api_key=settings.openai_api_key)


async def transcribe_audio(audio_bytes: bytes, filename: str) -> str:
    """
    Send audio bytes to OpenAI Whisper and return the transcript.

    Args:
        audio_bytes: The raw bytes of the uploaded audio file.
        filename:    Original filename — used to infer the file extension
                     so Whisper knows the format.

    Returns:
        The transcript as a plain string.

    Raises:
        ValueError:  If the transcript is empty or unusable.
        RuntimeError: If the ASR API call fails.
    """
    # Determine the file extension so the temp file has the right suffix
    suffix = Path(filename).suffix.lower() or ".mp3"

    tmp_path: str | None = None
    try:
        # Write bytes to a named temp file (Whisper SDK needs a real file handle)
        with tempfile.NamedTemporaryFile(
            suffix=suffix, delete=False
        ) as tmp_file:
            tmp_file.write(audio_bytes)
            tmp_path = tmp_file.name

        logger.info(
            "Sending audio to Whisper: file=%s size=%d bytes model=%s",
            filename,
            len(audio_bytes),
            settings.whisper_model,
        )

        # Open the temp file and call Whisper
        with open(tmp_path, "rb") as audio_file:
            response = _client.audio.transcriptions.create(
                model=settings.whisper_model,
                file=audio_file,
                response_format="text",  # plain string, no timestamps needed
            )

        # response is a plain string when response_format="text"
        transcript: str = response if isinstance(response, str) else str(response)
        transcript = transcript.strip()

        if not transcript:
            raise ValueError(
                "Whisper returned an empty transcript. "
                "The audio may be silent, too short, or contain no speech."
            )

        logger.info(
            "Transcription complete: %d characters", len(transcript)
        )
        return transcript

    except (APIError, APITimeoutError, RateLimitError) as exc:
        logger.error("Whisper API error: %s", exc)
        raise RuntimeError(f"Transcription failed: {exc}") from exc

    finally:
        # Always clean up the temporary file
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)
