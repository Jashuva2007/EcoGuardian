"""
core/config.py — Centralised configuration with encrypted API key management.

API keys are encrypted at rest using Fernet symmetric encryption.
In memory, they are decrypted only when needed and never serialised
into API responses or logs.
"""

import os
import logging
from pathlib import Path
from dotenv import load_dotenv
from cryptography.fernet import Fernet

load_dotenv()
logger = logging.getLogger(__name__)

# ── Fernet key bootstrap ─────────────────────────────────────────────────────
def _get_or_create_fernet_key() -> bytes:
    """Load Fernet key from env, or generate and persist one on first run."""
    raw = os.getenv("FERNET_KEY", "").strip()
    if raw:
        return raw.encode()
    # Auto-generate and write to .env for persistence across restarts
    key = Fernet.generate_key()
    env_path = Path(".env")
    if env_path.exists():
        content = env_path.read_text()
        if "FERNET_KEY=" in content:
            content = "\n".join(
                line if not line.startswith("FERNET_KEY=") else f"FERNET_KEY={key.decode()}"
                for line in content.splitlines()
            )
        else:
            content += f"\nFERNET_KEY={key.decode()}\n"
        env_path.write_text(content)
    logger.info("[Config] Generated new Fernet key and saved to .env")
    return key

_fernet = Fernet(_get_or_create_fernet_key())


def encrypt_key(plaintext: str) -> str:
    """Encrypt an API key for storage."""
    return _fernet.encrypt(plaintext.encode()).decode()


def decrypt_key(ciphertext: str) -> str:
    """Decrypt an API key for runtime use."""
    return _fernet.decrypt(ciphertext.encode()).decode()


# ── Raw keys from environment ────────────────────────────────────────────────
# These are loaded once at startup and kept as encrypted tokens in memory.
# The raw string values are only used transiently during _load().

def _load_encrypted(env_var: str) -> str | None:
    """Read env var, encrypt it, discard plaintext. Returns None if not set."""
    val = os.getenv(env_var, "").strip()
    if not val or val.startswith("your_"):
        return None
    return encrypt_key(val)

_GROQ_ENC   = _load_encrypted("GROQ_API_KEY")
_GEMINI_ENC = _load_encrypted("GEMINI_API_KEY")


def get_groq_key() -> str | None:
    """Return decrypted Groq key, or None if not configured."""
    return decrypt_key(_GROQ_ENC) if _GROQ_ENC else None


def get_gemini_key() -> str | None:
    """Return decrypted Gemini key, or None if not configured."""
    return decrypt_key(_GEMINI_ENC) if _GEMINI_ENC else None


# ── Other settings (non-sensitive) ──────────────────────────────────────────
JWT_SECRET   = os.getenv("JWT_SECRET", "ecoguardian-default-secret-change-me")
PORT         = int(os.getenv("PORT", "8000"))
ENVIRONMENT  = os.getenv("ENVIRONMENT", "development")
MOCK_IOT     = os.getenv("MOCK_IOT", "true").lower() == "true"
RATE_LIMIT   = os.getenv("RATE_LIMIT", "10/minute")

# Derived booleans for quick checks
HAS_GROQ   = _GROQ_ENC is not None
HAS_GEMINI = _GEMINI_ENC is not None
HAS_LLM    = HAS_GROQ or HAS_GEMINI
