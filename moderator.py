import re
import time
from typing import Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

import config

MODEL = "gemini-2.5-flash"

Category = Literal["normal", "spam", "toxicity", "advertising", "nsfw"]
Action = Literal["allow", "manual_review", "auto_remove"]

SYSTEM = """\
You are a chat moderation classifier for a community Discord server. Classify ONE
message into exactly one category:
- normal: benign, on-topic, or harmless chatter
- spam: repetitive junk, flooding, scams, mass-mention bait
- toxicity: insults, harassment, hate speech, threats
- advertising: unsolicited promotion, self-promo links, "buy/join my..."
- nsfw: sexual or graphic content, or clear hints toward it

Also give confidence 0-1 that the message truly belongs to that (non-normal)
category — be well-calibrated; use mid-range values when genuinely unsure. For
'normal', confidence is how sure you are it's fine. Add a short reason."""

_URL_RE = re.compile(r"https?://|www\.|\.\w{2,}/", re.I)
_SKIP_MAX_LEN = 12


class ModerationResult(BaseModel):
    category: Category
    confidence: float = Field(ge=0, le=1)
    reason: str


class QuotaExhaustedError(RuntimeError):
    pass


def prefilter_allow(text: str) -> bool:
    t = text.strip()
    if not t:
        return True
    if len(t) <= _SKIP_MAX_LEN and not _URL_RE.search(t) and t.isprintable():
        if not re.search(r"(.)\1{4,}", t):
            return True
    return False


def decide(result: ModerationResult) -> Action:
    if result.category == "normal":
        return "allow"
    if result.confidence >= config.AUTO_REMOVE_THRESHOLD:
        return "auto_remove"
    if result.confidence >= config.REVIEW_THRESHOLD:
        return "manual_review"
    return "allow"


def _is_rate_limit(err: Exception) -> bool:
    return "429" in str(err) or "RESOURCE_EXHAUSTED" in str(err)


def _is_daily_quota(err: Exception) -> bool:
    return "PerDay" in str(err) or "RequestsPerDay" in str(err)


def _retry_after(err: Exception) -> float | None:
    m = re.search(r"retryDelay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s", str(err))
    return float(m.group(1)) if m else None


class RotatingClient:
    def __init__(self, keys: list[str], min_interval: float | None = None):
        if not keys:
            raise RuntimeError(
                "No Gemini API keys. Set GEMINI_API_KEYS (comma-separated) or GEMINI_API_KEY "
                "in .env — get free keys at https://ai.google.dev."
            )
        self._clients = [genai.Client(api_key=k) for k in keys]
        self._i = 0
        self._min_interval = config.MIN_INTERVAL_S if min_interval is None else min_interval
        self._last = 0.0

    @property
    def key_count(self) -> int:
        return len(self._clients)

    def _pace(self) -> None:
        wait = self._min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.monotonic()

    def classify(self, text: str, retries: int = 2) -> ModerationResult:
        cfg = types.GenerateContentConfig(
            system_instruction=SYSTEM, response_mime_type="application/json",
            response_schema=ModerationResult, temperature=0,
        )
        exhausted = 0
        while exhausted < len(self._clients):
            client = self._clients[self._i]
            for attempt in range(retries + 1):
                try:
                    self._pace()
                    resp = client.models.generate_content(
                        model=MODEL, contents=f"Message:\n{text}", config=cfg)
                    if isinstance(resp.parsed, ModerationResult):
                        return resp.parsed
                    return ModerationResult.model_validate_json(resp.text or "")
                except Exception as err:
                    if _is_rate_limit(err) and _is_daily_quota(err):
                        break
                    if attempt >= retries:
                        if _is_rate_limit(err):
                            break
                        raise
                    time.sleep((_retry_after(err) or 1.5 * (attempt + 1)) + 0.5)
            self._i = (self._i + 1) % len(self._clients)
            exhausted += 1
        raise QuotaExhaustedError("all configured Gemini keys have hit their daily quota")
