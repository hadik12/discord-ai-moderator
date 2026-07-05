import os

from dotenv import load_dotenv

load_dotenv()


def api_keys() -> list[str]:
    multi = os.environ.get("GEMINI_API_KEYS", "")
    keys = [k.strip() for k in multi.split(",") if k.strip()]
    if not keys:
        single = os.environ.get("GEMINI_API_KEY", "").strip()
        keys = [single] if single else []
    return keys


DISCORD_TOKEN = os.environ.get("DISCORD_BOT_TOKEN", "")

MOD_LOG_CHANNEL_ID = int(os.environ.get("MOD_LOG_CHANNEL_ID") or 0) or None

AUTO_REMOVE_THRESHOLD = float(os.environ.get("AUTO_REMOVE_THRESHOLD", "0.85"))
REVIEW_THRESHOLD = float(os.environ.get("REVIEW_THRESHOLD", "0.5"))

MIN_INTERVAL_S = float(os.environ.get("GEMINI_MIN_INTERVAL", "2.0"))
