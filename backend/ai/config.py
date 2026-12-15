"""Configuration loader for the Spendora AI service (environment-driven, zero hardcoded secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent

load_dotenv(BACKEND_DIR / ".env")
load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    mongodb_uri: str
    db_name: str
    llm_provider: str
    llm_model: str
    llm_api_key: str
    llm_base_url: str
    enable_simulation_lab: bool
    model_store: str
    cors_origin: str
    internal_proxy_secret: str
    ai_port: int
    cold_start_min_txns: int = 60
    cold_start_min_months: int = 2
    llm_timeout_s: float = 25.0
    llm_max_retries: int = 2
    llm_temperature: float = 0.2
    llm_max_tokens: int = 400

    @property
    def llm_is_configured(self) -> bool:
        if self.llm_provider == "ollama":
            return bool(self.llm_model)
        return bool(self.llm_provider and self.llm_api_key)


def get_settings() -> Settings:
    provider = (os.getenv("LLM_PROVIDER") or "").strip().lower()
    return Settings(
        mongodb_uri=os.getenv("MONGODB_URI") or os.getenv("DATABASE_URL") or "",
        db_name=os.getenv("MONGODB_DB_NAME", "expenseTrackerDB"),
        llm_provider=provider,
        llm_model=(os.getenv("LLM_MODEL") or ("qwen3.5:4b" if provider == "ollama" else "")).strip(),
        llm_api_key=(os.getenv("LLM_API_KEY") or "").strip(),
        llm_base_url=(os.getenv("LLM_BASE_URL") or os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").strip().rstrip("/"),
        enable_simulation_lab=os.getenv("ENABLE_SIMULATION_LAB", "true").strip().lower()
        not in {"0", "false", "no", "off"},
        model_store=os.getenv("MODEL_STORE", "mongodb").strip().lower(),
        cors_origin=os.getenv("FRONTEND_ORIGIN", "http://localhost:5173").strip(),
        internal_proxy_secret=os.getenv("INTERNAL_AI_SECRET", "").strip(),
        ai_port=int(os.getenv("AI_PORT", "8001")),
        llm_timeout_s=float(os.getenv("LLM_TIMEOUT_S", "60.0" if provider == "ollama" else "15.0")),
    )
