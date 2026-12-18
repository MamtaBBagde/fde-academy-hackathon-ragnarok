"""LLM, Vision, and Audio client with multi-provider fallback and disk caching."""
import base64
import hashlib
import json
import os
import tempfile
from typing import Any

from openai import OpenAI

from config import CACHE_DIR, MODELS, VISION_MODELS


# Serverless hosts (Vercel) mount the app read-only: read the bundled cache, write new entries to the temp dir.
_TMP_CACHE_DIR = os.path.join(tempfile.gettempdir(), "lanesure-cache")


def _cache_name(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8", errors="ignore")).hexdigest()[:24] + ".json"


def _cache_path(namespace: str, key: str) -> str:
    return os.path.join(CACHE_DIR, namespace, _cache_name(key))


def _read_cache(namespace: str, key: str) -> Any | None:
    for base in (CACHE_DIR, _TMP_CACHE_DIR):
        path = os.path.join(base, namespace, _cache_name(key))
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    return json.load(f).get("value")
            except Exception:
                continue
    return None


def _write_cache(namespace: str, key: str, value: Any) -> None:
    path = None
    for base in (CACHE_DIR, _TMP_CACHE_DIR):
        try:
            os.makedirs(os.path.join(base, namespace), exist_ok=True)
            path = os.path.join(base, namespace, _cache_name(key))
            if os.access(os.path.dirname(path), os.W_OK):
                break
        except OSError:
            path = None
    if not path:
        return
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"value": value}, f, ensure_ascii=False)
    except Exception:
        pass


def has_any_api_key() -> bool:
    for _, _, key_env in MODELS:
        if key_env == "NONE" or os.environ.get(key_env, "").strip():
            return True
    return False


def chat_completion(
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 600,
    temperature: float = 0.0,
    use_cache: bool = True,
) -> str | None:
    """Call the configured LLM_CHAIN with fallback and optional disk cache."""
    if os.environ.get("LLM_MOCK"):
        return None

    cache_key = f"{system_prompt}\n---\n{user_prompt}"
    if use_cache:
        cached = _read_cache("llm", cache_key)
        if cached is not None:
            return cached

    errors = []
    for base_url, model, key_env in MODELS:
        key = os.environ.get(key_env, "").strip()
        if key_env != "NONE" and not key:
            errors.append(f"{model}: {key_env} empty")
            continue
        try:
            client = OpenAI(base_url=base_url, api_key=key or "none", timeout=35)
            out = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=max_tokens,
                temperature=temperature,
            )
            content = out.choices[0].message.content
            if content:
                if use_cache:
                    _write_cache("llm", cache_key, content)
                return content
        except Exception as e:
            errors.append(f"{model}: {type(e).__name__}")
    return None


def vision_extract(image_bytes: bytes, file_sha: str, hint: str = "") -> str | None:
    """Extract text/tables/handwriting from an image using Vision LLM, cached by SHA256."""
    cached = _read_cache("vision", file_sha)
    if cached is not None:
        return cached
    if os.environ.get("LLM_MOCK"):
        return None

    b64 = base64.b64encode(image_bytes).decode("ascii")
    prompt = (
        "Transcribe ALL text, numbers, tables, dates, names, IDs, and handwritten notes "
        "from this image verbatim. If there is a struck-through number and a corrected number, "
        "explicitly state both (e.g. 'struck through: X, corrected to: Y'). "
        "If the image is illegible/corrupted fax noise, state 'UNREADABLE_FAX'."
    )
    if hint:
        prompt += f"\nContext hint: {hint}"

    for base_url, model, key_env in VISION_MODELS:
        key = os.environ.get(key_env, "").strip()
        if key_env != "NONE" and not key:
            continue
        try:
            client = OpenAI(base_url=base_url, api_key=key or "none", timeout=40)
            out = client.chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                        ],
                    }
                ],
                max_tokens=800,
                temperature=0.0,
            )
            text = out.choices[0].message.content
            if text:
                _write_cache("vision", file_sha, text)
                return text
        except Exception:
            continue
    return None


def transcribe_audio(wav_path: str, file_sha: str) -> str | None:
    """Transcribe a WAV file using Groq Whisper API, cached by SHA256."""
    cached = _read_cache("audio", file_sha)
    if cached is not None:
        return cached
    if os.environ.get("LLM_MOCK"):
        return None

    groq_key = os.environ.get("GROQ_API_KEY", "").strip()
    if not groq_key:
        return None

    try:
        client = OpenAI(base_url="https://api.groq.com/openai/v1", api_key=groq_key, timeout=45)
        with open(wav_path, "rb") as audio_file:
            transcript = client.audio.transcriptions.create(
                model="whisper-large-v3-turbo",
                file=audio_file,
                response_format="text",
            )
        text = str(transcript).strip()
        if text:
            _write_cache("audio", file_sha, text)
            return text
    except Exception:
        pass
    return None
