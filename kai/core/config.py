from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


def _bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def _int(name: str, default: int = 0) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


@dataclass(slots=True)
class Settings:
    # Required
    bot_token: str = os.getenv("BOT_TOKEN", "")
    owner_id: int = _int("OWNER_ID", 0)

    # AI
    ai_api_key: str = os.getenv("AI_API_KEY") or os.getenv("GROQ_API_KEY", "")
    ai_base_url: str = os.getenv("AI_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    ai_model: str = os.getenv("AI_MODEL", "llama-3.3-70b-versatile")
    ai_temperature: float = _float("AI_TEMPERATURE", 0.72)
    ai_max_tokens: int = _int("AI_MAX_TOKENS", 450)

    # Database
    mongo_uri: str = os.getenv("MONGO_URI", "")
    mongo_db_name: str = os.getenv("MONGO_DB_NAME", "kaidb")

    # Links / branding
    owner_username: str = os.getenv("OWNER_USERNAME", "imceobiitxh")
    support_link: str = os.getenv("SUPPORT_LINK", "")
    updates_channel: str = os.getenv("UPDATES_CHANNEL", "")
    start_image: str = os.getenv("START_IMAGE", "")
    bot_username: str = os.getenv("BOT_USERNAME", "kaichitbot")

    # Logging
    log_group_id: int = _int("LOG_GROUP_ID", 0)

    # Payments — permanent shield
    upi_id: str = os.getenv("UPI_ID", "jaskaran0@yesfam")
    upi_qr_image: str = os.getenv("UPI_QR_IMAGE", "")  # file_id or URL
    permanent_shield_price_inr: int = _int("PERMANENT_SHIELD_PRICE_INR", 100)

    # Behaviour
    group_reply_mode: str = os.getenv("GROUP_REPLY_MODE", "mention_or_reply").lower()
    max_history_messages: int = _int("MAX_HISTORY_MESSAGES", 18)
    safe_romance_mode: bool = _bool("SAFE_ROMANCE_MODE", True)
    age_gate_enabled: bool = _bool("AGE_GATE_ENABLED", True)

    # Deployment
    webhook: bool = _bool("WEBHOOK", False)
    webhook_url: str = os.getenv("WEBHOOK_URL", "")
    port: int = _int("PORT", 8443)

    def validate(self) -> None:
        missing = []
        if not self.bot_token:
            missing.append("BOT_TOKEN")
        if not self.owner_id:
            missing.append("OWNER_ID")
        if missing:
            raise RuntimeError(f"Missing required env vars: {', '.join(missing)}")


settings = Settings()