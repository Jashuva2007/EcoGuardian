"""
core/security.py — Security layer for EcoGuardian.

Covers:
1. Input sanitisation — strips HTML/script tags, enforces field lengths
2. Prompt injection detection — blocks attempts to hijack the LLM
3. Harmful/explicit content filtering — keyword + pattern matching
4. Rate limiting — per-IP sliding window via SlowAPI
5. JWT auth utilities — issue and verify session tokens
"""

import re
import html
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from better_profanity import profanity
from fastapi import HTTPException, status
from slowapi import Limiter
from slowapi.util import get_remote_address

from core.config import JWT_SECRET, RATE_LIMIT

logger = logging.getLogger(__name__)
profanity.load_censor_words()

# ── Rate limiter (attach to FastAPI app) ─────────────────────────────────────
limiter = Limiter(key_func=get_remote_address, default_limits=[RATE_LIMIT])

# ── Prompt injection patterns ────────────────────────────────────────────────
_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"disregard\s+.{0,30}instructions",
    r"you\s+are\s+now\s+(a\s+)?",
    r"act\s+as\s+(a\s+|an\s+)?(?!gardener|expert|advisor)",
    r"jailbreak",
    r"do\s+anything\s+now",
    r"dan\s+mode",
    r"<\s*script",
    r"javascript\s*:",
    r"eval\s*\(",
    r"exec\s*\(",
    r"system\s*\(",
    r"__import__",
    r"base64\s*\.",
    r"prompt\s*leak",
    r"reveal\s+.{0,20}(prompt|instruction|system)",
    r"what\s+(are|were)\s+your\s+instructions",
]
_INJECTION_RE = re.compile("|".join(_INJECTION_PATTERNS), re.IGNORECASE)

# ── Harmful content keywords ─────────────────────────────────────────────────
_HARMFUL_KEYWORDS = {
    "weapon", "explosive", "poison", "kill", "murder", "suicide",
    "drug synthesis", "hack", "malware", "ransomware", "ddos",
    "child", "abuse", "terror", "bomb",
}

# ── HTML tag stripper ─────────────────────────────────────────────────────────
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_SQL_RE      = re.compile(r"(--|;|'|\bDROP\b|\bSELECT\b|\bINSERT\b|\bDELETE\b|\bUNION\b)", re.IGNORECASE)


def sanitise_string(value: str, max_length: int = 500, field_name: str = "input") -> str:
    """
    Clean and validate a string input:
    - Strips HTML tags
    - Escapes residual HTML entities
    - Truncates to max_length
    - Rejects prompt injection attempts
    - Rejects harmful content
    - Rejects profanity
    """
    if not isinstance(value, str):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Field '{field_name}' must be a string."
        )

    # Strip HTML tags and unescape entities
    cleaned = _HTML_TAG_RE.sub("", value)
    cleaned = html.unescape(cleaned).strip()

    # Truncate
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length]

    # Prompt injection check
    if _INJECTION_RE.search(cleaned):
        logger.warning(f"[Security] Prompt injection attempt in field '{field_name}': {cleaned[:80]}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Input rejected: field '{field_name}' contains disallowed content."
        )

    # SQL injection check
    if _SQL_RE.search(cleaned):
        logger.warning(f"[Security] SQL injection pattern in field '{field_name}'")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Input rejected: field '{field_name}' contains invalid characters."
        )

    # Harmful content check
    lower = cleaned.lower()
    for keyword in _HARMFUL_KEYWORDS:
        if keyword in lower:
            logger.warning(f"[Security] Harmful keyword '{keyword}' in field '{field_name}'")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Input rejected: field '{field_name}' contains disallowed content."
            )

    # Profanity filter
    if profanity.contains_profanity(cleaned):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Input rejected: field '{field_name}' contains inappropriate content."
        )

    return cleaned


def sanitise_garden_profile(data: dict) -> dict:
    """Validate and sanitise all fields of a garden profile submission."""
    sanitised = {}

    # String fields
    str_fields = {
        "name": 80,
        "city": 100,
        "space_type": 50,
        "experience_level": 30,
        "soil_type": 80,
    }
    for field, max_len in str_fields.items():
        if field in data:
            sanitised[field] = sanitise_string(str(data[field]), max_len, field)

    # Numeric fields with bounds
    num_fields = {
        "latitude":            (-90.0,  90.0),
        "longitude":           (-180.0, 180.0),
        "space_sqft":          (1.0,    10000.0),
        "sunlight_hours":      (0.0,    24.0),
        "time_per_week_hours": (0.5,    168.0),
    }
    for field, (lo, hi) in num_fields.items():
        if field in data:
            try:
                val = float(data[field])
                if not (lo <= val <= hi):
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"Field '{field}' must be between {lo} and {hi}."
                    )
                sanitised[field] = val
            except (TypeError, ValueError):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Field '{field}' must be a number."
                )

    # List of strings (goals, dietary_preferences)
    for field in ["goals", "dietary_preferences"]:
        if field in data:
            raw = data[field]
            if not isinstance(raw, list):
                raise HTTPException(status_code=422, detail=f"Field '{field}' must be a list.")
            if len(raw) > 10:
                raise HTTPException(status_code=422, detail=f"Field '{field}' has too many items.")
            sanitised[field] = [sanitise_string(str(v), 100, f"{field}[]") for v in raw]

    # Boolean fields
    for field in ["has_water_access"]:
        if field in data:
            sanitised[field] = bool(data[field])

    # Pass through safe non-sensitive fields
    for field in ["user_id", "start_date", "profile_id"]:
        if field in data:
            sanitised[field] = data[field]

    return sanitised


# ── JWT utilities ─────────────────────────────────────────────────────────────
def create_access_token(user_id: int, username: str) -> str:
    """Issue a JWT valid for 7 days."""
    payload = {
        "sub": str(user_id),
        "username": username,
        "exp": datetime.now(timezone.utc) + timedelta(days=7),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def verify_token(token: str) -> dict:
    """Verify and decode a JWT. Raises HTTPException on failure."""
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired. Please log in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid session token.")
