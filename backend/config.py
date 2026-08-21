"""
config.py — Application configuration loaded from environment variables.

All settings are centralised here so no magic values are scattered
across the codebase.  The pydantic-settings BaseSettings class reads
values from .env automatically when python-dotenv is installed.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings — populated from .env or environment."""

    # OpenAI
    openai_api_key: str

    # Whisper (ASR)
    whisper_model: str = "whisper-1"

    # GPT (LLM)
    llm_model: str = "gpt-4o-mini"

    # File upload limits
    max_file_size_mb: int = 25

    # Allowed audio MIME types that Whisper accepts
    allowed_audio_types: list[str] = [
        "audio/mpeg",
        "audio/mp3",
        "audio/mp4",
        "audio/wav",
        "audio/x-wav",
        "audio/wave",
        "audio/ogg",
        "audio/webm",
        "audio/flac",
        "audio/x-flac",
        "audio/aac",
        "audio/m4a",
        "audio/x-m4a",
        "video/mp4",        # .mp4 files often have audio/video mime
        "video/webm",
        "application/octet-stream",  # some browsers send this for audio
    ]

    # Allowed file extensions (second line of defence)
    allowed_extensions: list[str] = [
        ".mp3", ".mp4", ".wav", ".m4a",
        ".ogg", ".webm", ".flac", ".aac",
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )


# Single shared instance imported everywhere
settings = Settings()
