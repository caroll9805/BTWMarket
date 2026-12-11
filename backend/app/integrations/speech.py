"""Speech-to-text for voice requests (Uzbek, Russian, English), via any OpenAI-compatible /audio/transcriptions API.

STT_PROVIDER = groq | openai | custom | none (default none)
- groq:   Whisper large-v3 on Groq (uses GROQ_API_KEY)
- openai: whisper-1 (uses OPENAI_API_KEY)
- custom: a self-hosted Whisper server with an OpenAI-compatible API (STT_BASE_URL, optional STT_API_KEY),
          e.g. faster-whisper-server running next to Docker. Free and offline once the model is downloaded.
STT_MODEL overrides the model name. Without a provider, transcribe() raises IntegrationUnavailable: the web app
then uses the browser's own speech recognition, and the Telegram bot asks for text.
"""
from __future__ import annotations

import json
import os
import secrets
import urllib.request

from .base import IntegrationUnavailable

PRESETS = {
    "groq": ("https://api.groq.com/openai/v1", "whisper-large-v3", "GROQ_API_KEY"),
    "openai": ("https://api.openai.com/v1", "whisper-1", "OPENAI_API_KEY"),
}


def multipart(fields: dict[str, str], file_field: str, filename: str, data: bytes, content_type: str) -> tuple[bytes, str]:
    boundary = f"----btw{secrets.token_hex(12)}"
    out = bytearray()
    for k, v in fields.items():
        out += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    out += (f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n").encode()
    out += data + f"\r\n--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


class STT:
    name = "none"

    def transcribe(self, audio: bytes, filename: str, language: str | None = None) -> str:
        raise IntegrationUnavailable("Voice recognition is not configured (set STT_PROVIDER=groq|openai|custom)")


class OpenAICompatibleSTT(STT):
    def __init__(self, name: str, base_url: str, model: str, api_key: str | None):
        self.name, self.base, self.model, self.key = name, base_url.rstrip("/"), model, api_key

    def transcribe(self, audio: bytes, filename: str, language: str | None = None) -> str:
        fields = {"model": self.model, "response_format": "json", "temperature": "0"}
        if language in ("uz", "ru", "en", "tr", "zh"):
            fields["language"] = language
        body, ctype = multipart(fields, "file", filename or "voice.ogg", audio, "application/octet-stream")
        headers = {"content-type": ctype, "user-agent": "BTWMarket/0.8"}  # Groq blocks the urllib default UA
        if self.key:
            headers["authorization"] = f"Bearer {self.key}"
        req = urllib.request.Request(f"{self.base}/audio/transcriptions", data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                text = (json.loads(r.read()).get("text") or "").strip()
        except Exception as e:  # noqa: BLE001 — network or provider error: say so, never invent a transcript
            raise IntegrationUnavailable(f"Voice recognition failed ({self.name}): {e}") from e
        if not text:
            raise IntegrationUnavailable("Couldn't hear any words in this recording")
        return text


def get_stt() -> STT:
    name = (os.getenv("STT_PROVIDER") or "none").strip().lower()
    if name in PRESETS:
        base, model, key_env = PRESETS[name]
        key = os.getenv(key_env) or os.getenv("STT_API_KEY")
        if not key:
            return STT()
        return OpenAICompatibleSTT(name, os.getenv("STT_BASE_URL") or base, os.getenv("STT_MODEL") or model, key)
    if name == "custom" and os.getenv("STT_BASE_URL"):
        return OpenAICompatibleSTT("custom", os.environ["STT_BASE_URL"], os.getenv("STT_MODEL") or "whisper-1", os.getenv("STT_API_KEY"))
    return STT()
