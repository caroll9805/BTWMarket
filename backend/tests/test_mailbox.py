"""A real mailbox: encoded subjects and HTML-only replies are read, demo addresses are never mailed for real, the From is
the account itself, and a marketplace's support address is never taken for a seller's."""
from email.message import EmailMessage

import pytest

from app.agent.discovery import pick_email
from app.integrations.base import IntegrationUnavailable
from app.integrations.messaging import EmailChannel, _header, _text


def _env(monkeypatch, **kw):
    for k in ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM", "SMTP_SSL", "IMAP_HOST", "IMAP_USER", "IMAP_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    for k, v in kw.items():
        monkeypatch.setenv(k, v)


def test_real_mailbox_sends_as_the_account_and_refuses_demo_addresses(monkeypatch):
    _env(monkeypatch, SMTP_HOST="smtp.gmail.com", SMTP_PORT="465", SMTP_USER="buyer.desk@gmail.com", SMTP_FROM="procurement@procura.local",
         IMAP_HOST="imap.gmail.com")
    ch = EmailChannel()
    assert ch.sender == "buyer.desk@gmail.com" and ch.use_ssl and ch.imap_user == "buyer.desk@gmail.com"
    for to in ("sales@example.com", "x@supplier.local", "a@b.test"):
        with pytest.raises(IntegrationUnavailable):
            ch.send(to, "s", "b", "RFQ-00000000-000000")


def test_mailpit_still_accepts_anything(monkeypatch):
    _env(monkeypatch, SMTP_HOST="mailpit", SMTP_PORT="1025", SMTP_TLS="false")
    ch = EmailChannel()
    assert ch.is_test_server and not ch.use_ssl and ch.sender == "procurement@btwmarket.local"


def test_encoded_subject_and_html_only_reply_are_readable():
    assert "[RFQ-1A2B3C4D-0F0F0F]" in _header("=?UTF-8?B?" + __import__("base64").b64encode("Re: Запрос цены [RFQ-1A2B3C4D-0F0F0F]".encode()).decode() + "?=")
    m = EmailMessage()
    m.set_content("<html><body><p>Narxi 268 000 so'm</p><div>3 kunda</div><script>x()</script></body></html>", subtype="html")
    t = _text(m)
    assert "268 000" in t and "3 kunda" in t and "<" not in t and "x()" not in t


def test_thread_tag_is_found_in_a_reply_subject():
    from app.workers.tasks import THREAD_RE
    assert THREAD_RE.search("Re: Bug'doy uni [RFQ-1A2B3C4D-0F0F0F]")


def test_lead_email_is_the_companys_own():
    assert pick_email(["support@flagma.uz", "sales@goldenmill.uz"], "goldenmill.uz") == "sales@goldenmill.uz"
    assert pick_email(["support@flagma.uz"], "goldenmill.uz") is None
    assert pick_email(["info@partner-bank.uz", "goldenmill@gmail.com"], "www.goldenmill.uz") == "goldenmill@gmail.com"
    assert pick_email(["logo@2x.png"], "a.uz") is None
