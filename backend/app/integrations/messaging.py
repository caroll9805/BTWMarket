"""Email channel (SMTP outbound, IMAP inbound). Real implementations using the standard library.

Development uses Mailpit (docker-compose). A real mailbox (Gmail, Yandex, Mail.ru, a company domain) works with the same
settings: SMTP on 587 (STARTTLS) or 465 (SSL), IMAP over SSL. The inbox poller only touches mail that belongs to a deal,
so a shared or personal mailbox keeps its other unread mail unread.
WhatsApp/Telegram are NOT supported here: no authorised integration exists in this codebase.
"""
from __future__ import annotations

import email
import imaplib
import os
import re
import smtplib
import uuid
from datetime import date, timedelta
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from .base import Health, IntegrationUnavailable

# Addresses that can never be a real recipient. Demo and test data use them; a real mailbox must not try to send there.
RESERVED = re.compile(r"@(?:[\w-]+\.)*(?:example\.(?:com|org|net)|[\w-]+\.(?:local|test|invalid|localhost|example))$", re.I)
TEST_HOSTS = {"mailpit", "localhost", "127.0.0.1", "mailhog"}
INBOX_DAYS = 21  # the poller looks at unread mail from the last three weeks only


def _header(v) -> str:
    """Decode RFC 2047 words: replies in Russian or Uzbek arrive as =?UTF-8?B?...?= and would hide the [RFQ-…] tag."""
    if not v:
        return ""
    try:
        return str(make_header(decode_header(v)))
    except Exception:  # noqa: BLE001 — a malformed header is kept as it came
        return str(v)


def _text(msg) -> str:
    plain, html = "", ""
    parts = msg.walk() if msg.is_multipart() else [msg]
    for part in parts:
        if part.get_filename() or part.get_content_maintype() != "text":
            continue
        raw = part.get_payload(decode=True) or b""
        text = raw.decode(part.get_content_charset() or "utf-8", "replace")
        if part.get_content_subtype() == "plain":
            plain += text
        elif part.get_content_subtype() == "html":
            html += text
    if plain.strip():
        return plain
    # HTML-only replies (common from phone mail apps): keep the words, drop the markup
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", html)
    return re.sub(r"[ \t]+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


class EmailChannel:
    def __init__(self):
        self.host = os.getenv("SMTP_HOST")
        self.port = int(os.getenv("SMTP_PORT", "587"))
        self.user = os.getenv("SMTP_USER") or None
        self.password = os.getenv("SMTP_PASSWORD")
        self.use_tls = os.getenv("SMTP_TLS", "true").lower() == "true"
        self.use_ssl = os.getenv("SMTP_SSL", "").lower() == "true" or self.port == 465
        sender = os.getenv("SMTP_FROM") or ""
        # A real provider rejects a made-up From (Gmail rewrites it, others bounce): fall back to the account itself.
        if self.user and (not sender or sender.endswith(".local")) and not self.is_test_server:
            sender = self.user
        self.sender = sender or "procurement@btwmarket.local"
        self.sender_name = os.getenv("SMTP_FROM_NAME", "BTWMarket")
        self.reply_to = os.getenv("SMTP_REPLY_TO") or None
        self.imap_host = os.getenv("IMAP_HOST")
        self.imap_port = int(os.getenv("IMAP_PORT", "993"))
        self.imap_user = os.getenv("IMAP_USER") or self.user
        self.imap_password = os.getenv("IMAP_PASSWORD") or (self.password if self.imap_user == self.user else None)

    @property
    def configured(self):
        return bool(self.host)

    @property
    def is_test_server(self) -> bool:
        return (self.host or "").lower() in TEST_HOSTS

    def _smtp(self, timeout=30):
        if self.use_ssl:
            s = smtplib.SMTP_SSL(self.host, self.port, timeout=timeout)
        else:
            s = smtplib.SMTP(self.host, self.port, timeout=timeout)
            if self.use_tls:
                s.starttls()
        if self.user:
            s.login(self.user, self.password or "")
        return s

    def send(self, to: str, subject: str, body: str, thread_ref: str, in_reply_to: str | None = None) -> str:
        if not self.configured:
            raise IntegrationUnavailable("Email is not configured (SMTP_HOST)")
        if not self.is_test_server and RESERVED.search(to.strip()):
            raise IntegrationUnavailable(f"Not sending to a test/demo address through a real mailbox: {to}")
        msg = EmailMessage()
        msg["From"] = formataddr((self.sender_name, self.sender)) if self.sender_name else self.sender
        msg["To"], msg["Subject"] = to, subject
        if self.reply_to:
            msg["Reply-To"] = self.reply_to
        msg_id = make_msgid(idstring=f"procura-{thread_ref}-{uuid.uuid4().hex[:6]}")
        msg["Message-ID"] = msg_id
        msg["X-BTW-Thread"] = thread_ref
        if in_reply_to:
            msg["In-Reply-To"] = in_reply_to
            msg["References"] = in_reply_to
        msg.set_content(body)
        with self._smtp() as s:
            s.send_message(msg)
        return msg_id

    def _imap(self):
        if not self.imap_host:
            raise IntegrationUnavailable("Inbound email is not configured (IMAP_HOST)")
        m = imaplib.IMAP4_SSL(self.imap_host, self.imap_port, timeout=30)
        m.login(self.imap_user or "", self.imap_password or "")
        return m

    def fetch_unseen(self) -> list[dict]:
        """Unread mail of the last weeks, read without marking it read (BODY.PEEK). Call mark_seen for what was used."""
        out = []
        with self._imap() as m:
            m.select("INBOX")
            since = (date.today() - timedelta(days=INBOX_DAYS)).strftime("%d-%b-%Y")
            _, ids = m.uid("search", None, "UNSEEN", "SINCE", since)
            for uid in (ids[0] or b"").split()[-200:]:
                _, data = m.uid("fetch", uid, "(BODY.PEEK[])")
                raw = next((d[1] for d in data if isinstance(d, tuple)), None)
                if not raw:
                    continue
                msg = email.message_from_bytes(raw)
                out.append({"uid": uid.decode(), "message_id": msg.get("Message-ID"), "in_reply_to": msg.get("In-Reply-To"),
                            "references": msg.get("References") or "", "from": _header(msg.get("From")),
                            "subject": _header(msg.get("Subject")), "body": _text(msg)})
        return out

    def mark_seen(self, uids: list[str]) -> None:
        if not uids:
            return
        with self._imap() as m:
            m.select("INBOX")
            m.uid("store", ",".join(uids), "+FLAGS", "(\\Seen)")

    def check(self) -> dict:
        """Log in to SMTP and IMAP without sending anything. Used by `python -m app.integrations.mailcheck`."""
        out = {"smtp": None, "imap": None, "from": self.sender, "test_server": self.is_test_server}
        if not self.configured:
            out["smtp"] = "SMTP_HOST not set"
        else:
            try:
                with self._smtp(timeout=15) as s:
                    s.noop()
                out["smtp"] = "ok"
            except Exception as exc:  # noqa: BLE001
                out["smtp"] = f"{type(exc).__name__}: {exc}"
        if not self.imap_host:
            out["imap"] = "IMAP_HOST not set (replies must be pasted by hand)"
        else:
            try:
                with self._imap() as m:
                    _, n = m.select("INBOX", readonly=True)
                out["imap"] = f"ok ({int(n[0])} messages in INBOX)"
            except Exception as exc:  # noqa: BLE001
                out["imap"] = f"{type(exc).__name__}: {exc}"
        return out

    def health(self) -> Health:
        if not self.configured:
            return Health("email", False, False, "SMTP_HOST not set")
        try:
            with self._smtp(timeout=10) as s:
                s.noop()
            return Health("email", True, True)
        except Exception as exc:
            return Health("email", True, False, str(exc))
