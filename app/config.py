"""Configuration and environment loading for LaneSure Claims Assistant."""
from datetime import date
import os

_APP_DIR = os.path.dirname(os.path.abspath(__file__))
_ENV_PATH = os.path.join(_APP_DIR, ".env")

if os.path.exists(_ENV_PATH):
    with open(_ENV_PATH, encoding="utf-8-sig") as _f:
        for _line in _f:
            _key, _eq, _val = _line.strip().partition("=")
            if _eq and not _key.startswith("#") and _val.strip():
                os.environ.setdefault(_key.strip(), _val.strip())

DATA_DIR = os.environ.get("DATA_DIR", os.path.join(_APP_DIR, "..", "data"))
CACHE_DIR = os.environ.get("CACHE_DIR", os.path.join(_APP_DIR, ".cache"))
SCENARIO_DATE = date(2026, 12, 18)

DEFAULT_LLM_CHAIN = (
    "https://api.groq.com/openai/v1|openai/gpt-oss-20b|GROQ_API_KEY,"
    "https://openrouter.ai/api/v1|google/gemma-4-31b-it:free|OPENROUTER_API_KEY"
)
MODELS = [
    m.split("|")
    for m in os.environ.get("LLM_CHAIN", DEFAULT_LLM_CHAIN).split(",")
    if m.count("|") == 2
]

# Vision / Audio models for multimodal ingestion (cached by file SHA256)
VISION_MODELS = [
    m.split("|")
    for m in os.environ.get(
        "VISION_CHAIN",
        "https://openrouter.ai/api/v1|google/gemma-3-27b-it:free|OPENROUTER_API_KEY,"
        "https://api.groq.com/openai/v1|meta-llama/llama-4-scout-17b-16e-instruct|GROQ_API_KEY",
    ).split(",")
    if m.count("|") == 2
]
