"""Telegram Bot API client (official HTTPS API, https://core.telegram.org/bots/api)."""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request

from .base import IntegrationUnavailable


class TelegramBot:
    def __init__(self, token: str | None = None):
        self.token = token or os.getenv("TELEGRAM_BOT_TOKEN", "")
        if not self.token:
            raise IntegrationUnavailable("TELEGRAM_BOT_TOKEN is not set")
        self.base = f"https://api.telegram.org/bot{self.token}"

    def _call(self, method: str, payload: dict, timeout: int = 35) -> dict:
        req = urllib.request.Request(f"{self.base}/{method}", data=json.dumps(payload).encode(), headers={"content-type": "application/json", "user-agent": "BTWMarket/0.8"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = json.loads(r.read())
        if not data.get("ok"):
            raise RuntimeError(f"Telegram {method} failed: {data.get('description')}")
        return data["result"]

    def send(self, chat_id: str, text: str, buttons: list[dict] | None = None, url: str | None = None) -> dict:
        payload = {"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": True}
        rows = []
        if buttons:
            rows.append([{"text": b["text"], "callback_data": b["data"][:64]} for b in buttons])
        if url and url.startswith("https://"):
            rows.append([{"text": "BTWMarket’da ochish", "url": url}])
        if rows:
            payload["reply_markup"] = {"inline_keyboard": rows}
        return self._call("sendMessage", payload, 15)

    def updates(self, offset: int | None, timeout: int = 25) -> list[dict]:
        payload = {"timeout": timeout, "allowed_updates": ["message", "callback_query"]}
        if offset is not None:
            payload["offset"] = offset
        return self._call("getUpdates", payload, timeout + 10)

    def download(self, file_id: str, max_bytes: int = 10 * 1024 * 1024) -> tuple[bytes, str]:
        """A file the user sent (voice, photo, document): bytes and its path on Telegram (for the extension)."""
        info = self._call("getFile", {"file_id": file_id}, 15)
        path = info.get("file_path") or ""
        if int(info.get("file_size") or 0) > max_bytes:
            raise RuntimeError("File is larger than 10 MB")
        with urllib.request.urlopen(f"{self.base.replace('/bot', '/file/bot')}/{path}", timeout=60) as r:
            return r.read(max_bytes + 1)[:max_bytes], path

    def answer_callback(self, callback_id: str, text: str = ""):
        return self._call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text[:190]}, 10)
