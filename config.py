import os
from dotenv import load_dotenv

load_dotenv()


def _get_streamlit_secret(key: str) -> str:
    """Safely read from st.secrets if running inside Streamlit."""
    try:
        import streamlit as st
        if hasattr(st, "secrets") and key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return ""


def get_api_keys() -> list[str]:
    """Return non-empty Gemini API keys in priority order (Key 1 -> Key 2)."""
    keys = []
    for env_name in ("GOOGLE_API_KEY_1", "GOOGLE_API_KEY_2", "GEMINI_API_KEY"):
        val = _get_streamlit_secret(env_name) or os.getenv(env_name, "").strip()
        if val and val not in keys:
            keys.append(val)
    return keys


PRIMARY_MODEL = (
    _get_streamlit_secret("GEMINI_MODEL")
    or os.getenv("GEMINI_MODEL", "gemini-3.6-flash").strip()
)

FALLBACK_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]


def get_model_chain() -> list[str]:
    """Primary model first, followed by deduplicated fallback models."""
    chain = []
    for m in [PRIMARY_MODEL] + FALLBACK_MODELS:
        if m and m not in chain:
            chain.append(m)
    return chain


# Guardrail & Session Limits (Option 4)
MAX_SESSION_SPEND_PKR = 25000  # Per-session simulated spend cap in PKR
SUPPORTED_AREAS = [
    "Clifton",
    "DHA",
    "PECHS",
    "Gulshan-e-Iqbal",
    "Gulistan-e-Johar",
    "North Nazimabad",
    "Nazimabad",
    "FB Area",
    "Saddar",
    "Malir",
    "Lyari",
    "Korangi",
]