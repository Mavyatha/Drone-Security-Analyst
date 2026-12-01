"""Application settings loaded from environment variables and optional Streamlit secrets."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=False)


def _inject_streamlit_secrets() -> None:
    """Safely mirror Streamlit Cloud secrets into os.environ when running inside Streamlit."""
    try:
        import streamlit as st  # noqa: WPS433

        if hasattr(st, "secrets"):
            for key, value in st.secrets.items():
                if isinstance(value, (str, int, float, bool)) and key not in os.environ:
                    os.environ[key] = str(value)
    except Exception:
        # Outside Streamlit runtime or no secrets.toml configured.
        pass


class Settings(BaseSettings):
    """Centralized configuration for Drone Security Analyst Agent."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = Field(
        default=f"sqlite:///{(BASE_DIR / 'data' / 'runtime' / 'drone_security.db').as_posix()}",
        alias="DATABASE_URL",
    )

    # Providers
    vlm_provider: str = Field(default="auto", alias="VLM_PROVIDER")
    agent_provider: str = Field(default="auto", alias="AGENT_PROVIDER")

    # API Keys (never hardcoded)
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    google_api_key: str = Field(default="", alias="GOOGLE_API_KEY")
    huggingfacehub_api_token: str = Field(default="", alias="HUGGINGFACEHUB_API_TOKEN")

    # Models
    openai_vision_model: str = Field(default="gpt-4o-mini", alias="OPENAI_VISION_MODEL")
    openai_chat_model: str = Field(default="gpt-4o-mini", alias="OPENAI_CHAT_MODEL")
    gemini_vision_model: str = Field(default="gemini-2.0-flash", alias="GEMINI_VISION_MODEL")
    gemini_chat_model: str = Field(default="gemini-2.0-flash", alias="GEMINI_CHAT_MODEL")
    hf_vision_model: str = Field(
        default="Salesforce/blip-image-captioning-base",
        alias="HF_VISION_MODEL",
    )

    # Video & Paths
    frame_sample_interval_sec: float = Field(default=2.0, alias="FRAME_SAMPLE_INTERVAL_SEC")
    max_frames_per_video: int = Field(default=30, alias="MAX_FRAMES_PER_VIDEO")
    thumbnail_dir: Path = Field(
        default=BASE_DIR / "data" / "runtime" / "thumbnails",
        alias="THUMBNAIL_DIR",
    )
    upload_dir: Path = Field(
        default=BASE_DIR / "data" / "runtime" / "uploads",
        alias="UPLOAD_DIR",
    )
    sample_frames_path: Path = Field(
        default=BASE_DIR / "data" / "sample_frames.json",
    )

    # Security Rule Thresholds
    restricted_zones_raw: str = Field(
        default="Restricted Zone,Loading Dock,Server Room Perimeter,Back Fence",
        alias="RESTRICTED_ZONES",
    )
    high_priority_locations_raw: str = Field(
        default="Main Gate,Garage,Main Entrance",
        alias="HIGH_PRIORITY_LOCATIONS",
    )
    night_start_hour: int = Field(default=22, alias="NIGHT_START_HOUR")
    night_end_hour: int = Field(default=5, alias="NIGHT_END_HOUR")
    loitering_threshold_count: int = Field(default=2, alias="LOITERING_THRESHOLD_COUNT")
    repeated_vehicle_threshold: int = Field(default=2, alias="REPEATED_VEHICLE_THRESHOLD")
    min_altitude_meters: float = Field(default=5.0, alias="MIN_ALTITUDE_METERS")
    max_altitude_meters: float = Field(default=120.0, alias="MAX_ALTITUDE_METERS")

    # Context Management Bounds
    max_context_events: int = Field(default=15, alias="MAX_CONTEXT_EVENTS")
    max_context_frames: int = Field(default=10, alias="MAX_CONTEXT_FRAMES")
    max_context_alerts: int = Field(default=10, alias="MAX_CONTEXT_ALERTS")

    @property
    def restricted_zones(self) -> List[str]:
        return [z.strip() for z in self.restricted_zones_raw.split(",") if z.strip()]

    @property
    def high_priority_locations(self) -> List[str]:
        return [loc.strip() for loc in self.high_priority_locations_raw.split(",") if loc.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist."""
        self.thumbnail_dir.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        (BASE_DIR / "data" / "runtime").mkdir(parents=True, exist_ok=True)

    def configured_vlm_providers(self) -> List[str]:
        """Return available real VLM providers based on configured API keys."""
        available: List[str] = []
        if self.openai_api_key.strip():
            available.append("openai")
        if self.google_api_key.strip():
            available.append("gemini")
        if self.huggingfacehub_api_token.strip():
            available.append("huggingface")
        return available

    def resolved_vlm_provider(self) -> str:
        """Resolve effective VLM provider without failing when keys are absent."""
        pref = self.vlm_provider.strip().lower()
        if pref in {"openai", "gemini", "huggingface", "mock"}:
            return pref
        available = self.configured_vlm_providers()
        return available[0] if available else "unconfigured"

    def resolved_agent_provider(self) -> str:
        """Resolve effective LLM provider for the LangChain Security Analyst Agent."""
        pref = self.agent_provider.strip().lower()
        if pref in {"openai", "gemini", "rule_based"}:
            return pref
        if self.openai_api_key.strip():
            return "openai"
        if self.google_api_key.strip():
            return "gemini"
        return "rule_based"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance after inspecting environment and Streamlit secrets."""
    _inject_streamlit_secrets()
    settings = Settings()
    settings.ensure_directories()
    return settings


def reset_settings() -> None:
    """Clear cached settings (useful in tests or after runtime configuration updates)."""
    get_settings.cache_clear()
