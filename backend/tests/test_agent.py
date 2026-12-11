"""Agent-first deals (Phase 1): intake parsing, hard limits that can never be exceeded, offer scoring, and the whole
flow request → clarifying → sourcing → contacting → offers → negotiation → recommendation → one-tap approval.
Runs on SQLite with the orchestrator inline (no Celery, no delays, no network)."""
import os
import random
import tempfile
from datetime import date, timedelta
from decimal import Decimal

import pytest

pytest.importorskip("fastapi")

if "DATABASE_URL" not in os.environ:
    _tmp = tempfile.mkdtemp()
    os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/agent.db"
    os.environ["STORAGE_DIR"] = f"{_tmp}/uploads"
os.environ["LLM_PROVIDER"] = "none"
os.environ["AGENT_RUNNER"] = "inline"
os.environ["AGENT_DEMO_PACE"] = "0"
os.environ["BUYER_DEMO_EMAIL"] = "demo.buyer@example.com"
os.environ["BUYER_DEMO_PASSWORD"] = "demo-buyer-pass-1"
os.environ["SELLER_DEMO_EMAIL"] = "demo.seller@example.com"
os.environ["SELLER_DEMO_PASSWORD"] = "demo-seller-pass-1"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import demo_procurement, seed  # noqa: E402
from app.agent import intake  # noqa: E402
from app.agent.limits import (PRICE, COUNTRY, DEPOSIT, LATE, ARRIVAL_UNKNOWN, CURRENCY, DealLimits, OfferTerms, clamp_counter,  # noqa: E402
                              counter_allowed, violations, within)
from app.agent.tools import REGISTRY, ToolDenied, approval_token, call  # noqa: E402
from app.core import engine  # noqa: E402
from app.domain.money import ExchangeRate, RateTable  # noqa: E402
from app.main import app  # noqa: E402
from app.models import tables as T  # noqa: E402

client = TestClient(app)
AGENT_BUYER = "agent.buyer@example.com"
FLOUR = "200 qop oliy nav un kerak, 50 kg, 10 kun ichida Toshkentga, qopiga 380 000 soʻmgacha"


@pytest.fixture(scope="module", autouse=True)
def demo():
    T.Base.metadata.create_all(engine())
    seed.run()
    demo_procurement.run()


def buyer():
    from app.api import auth
    auth._attempts.clear()
    # A buyer of its own, so these deals don't change the demo buyer's dashboard that other test modules assert on.
    r = client.post("/api/auth/login", json={"email": AGENT_BUYER, "password": "correct-horse-1"})
    if r.status_code != 200:
        r = client.post("/api/auth/register", json={"email": AGENT_BUYER, "password": "correct-horse-1", "organization_name": "Agent Test Bakery"})
        assert r.status_code == 200, r.text
        with Session(engine()) as db:  # a bakery chain on the Business plan: room for many deals in this module
            u = db.scalar(select(T.User).where(T.User.email == AGENT_BUYER))
            org = db.scalar(select(T.OrganizationMember.organization_id).where(T.OrganizationMember.user_id == u.id))
            sub = db.scalar(select(T.Subscription).where(T.Subscription.organization_id == org))
            sub.plan_id = db.scalar(select(T.SubscriptionPlan.id).where(T.SubscriptionPlan.code == "business"))
            db.commit()
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


# ---------------- intake ----------------
@pytest.mark.parametrize("text,amount,per_unit", [
    (FLOUR, 380000, True),
    ("Нужно 200 мешков муки высшего сорта, 50 кг, в Ташкент за 10 дней, до 380 000 сум за мешок", 380000, True),
    ("I need 200 bags of flour, 50 kg, to Tashkent within 10 days, up to 380,000 sum per bag", 380000, True),
    ("Sement M400 50 kg, 600 qop, byudjet 35 mln so'm", 35_000_000, False),
    ("LED panel 3000 dona, up to $5.40 per unit", Decimal("5.40"), True),
])
def test_price_limit_parsing(text, amount, per_unit):
    pl = intake.parse_price_limit(text)
    assert pl is not None and pl.amount == Decimal(str(amount)) and pl.per_unit is per_unit


@pytest.mark.parametrize("text", ["200 qop un, 50 kg, Toshkentga", "LED panel 3000 dona, 10 kun gacha", "Нужно 500 кг сахара за 5 дней"])
def test_quantities_and_days_are_not_prices(text):
    assert intake.parse_price_limit(text) is None


def test_total_budget_becomes_unit_cap():
    pl = intake.parse_price_limit("600 qop sement, byudjet 36 mln so'm")
    assert intake.unit_cap(pl, 600) == Decimal("60000.00")


# ---------------- limits: never exceeded ----------------
RATES = RateTable([ExchangeRate("USD", "UZS", Decimal("12750"), "test", __import__("datetime").datetime(2026, 1, 1))])


def test_violations_each_limit():
    lim = DealLimits(Decimal("380000"), "UZS", date(2026, 12, 12), ["UZ", "KZ"], Decimal("30"))
    ok = OfferTerms(Decimal("350000"), "UZS", date(2026, 12, 10), "KZ", Decimal("30"))
    assert within(ok, lim, RATES)
    assert violations(OfferTerms(Decimal("381000"), "UZS", date(2026, 12, 10), "UZ"), lim, RATES) == [PRICE]
    assert violations(OfferTerms(Decimal("29"), "USD", date(2026, 12, 10), "UZ"), lim, RATES) == []          # 369 750 UZS
    assert violations(OfferTerms(Decimal("31"), "USD", date(2026, 12, 10), "UZ"), lim, RATES) == [PRICE]     # 395 250 UZS
    assert violations(OfferTerms(Decimal("1"), "EUR", date(2026, 12, 10), "UZ"), lim, RATES) == [CURRENCY]  # fail closed
    assert violations(OfferTerms(Decimal("1"), "UZS", date(2026, 12, 13), "UZ"), lim, RATES) == [LATE]
    assert violations(OfferTerms(Decimal("1"), "UZS", None, "UZ"), lim, RATES) == [ARRIVAL_UNKNOWN]
    assert violations(OfferTerms(Decimal("1"), "UZS", date(2026, 12, 1), "TR"), lim, RATES) == [COUNTRY]
    assert violations(OfferTerms(Decimal("1"), "UZS", date(2026, 12, 1), "UZ", Decimal("50")), lim, RATES) == [DEPOSIT]


def test_counters_never_exceed_the_cap_property():
    rnd = random.Random(7)
    for _ in range(2000):
        cap = Decimal(rnd.randint(1000, 500000))
        cur = rnd.choice(["UZS", "USD", "EUR"])
        lim = DealLimits(cap, "UZS")
        price = Decimal(rnd.randint(1, 600000)) if cur == "UZS" else Decimal(rnd.randint(1, 5000)) / 100
        safe = clamp_counter(price, cur, lim, RATES)
        if safe is not None:
            assert counter_allowed(safe, cur, lim, RATES)
            converted = safe if cur == "UZS" else safe * Decimal("12750")
            assert converted <= cap
        if cur == "EUR":
            assert safe is None  # no rate → never sent


# ---------------- tools & guard ----------------
def test_tool_registry_has_spec_tools():
    assert {"search_suppliers", "web_search", "send_message", "read_inbox", "convert_currency", "estimate_logistics",
            "get_price_history", "create_order", "notify_buyer"} <= set(REGISTRY)
    for t in REGISTRY.values():
        s = t.schema()
        assert s["type"] == "function" and s["function"]["parameters"]["type"] == "object"


# ---------------- the whole flow ----------------
def _deal(h, text=FLOUR):
    r = client.post("/api/deals", json={"text": text}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def _events(d, type_):
    return [e for e in d["events"] if e["type"] == type_]


def test_request_to_recommendation_to_approval():
    h = buyer()
    d = _deal(h)
    assert d["stage"] == "awaiting_approval", [e for e in d["events"] if e["type"] in ("stage", "message")]
    stages = [e["stage"] for e in _events(d, "stage")]
    assert stages[:6] == ["clarifying", "sourcing", "contacting", "negotiating", "awaiting_approval"][:len(stages[:6])] or \
        stages == ["clarifying", "sourcing", "contacting", "negotiating", "awaiting_approval"]
    assert d["limits"]["max_unit_price"] in ("380000", "380000.00") and d["limits"]["currency"] == "UZS"
    search = _events(d, "search")[0]
    assert search["suppliers"] >= 5 and search["countries"] >= 3
    contacted = _events(d, "contacted")
    assert len(contacted) >= 4 and all(c["supplier"]["at"] and c["supplier"]["name"] for c in contacted)
    assert any(e["type"] == "decline" for e in d["events"])  # Sibirskaya: MOQ 400 > 200 bags
    assert any(e.get("outside") for e in _events(d, "offer"))  # Anadolu: over price and late
    # every message the agent sent identifies it as BTWMarket's AI assistant
    with Session(engine()) as db:
        req = db.get(T.ProcurementRequest, __import__("uuid").UUID(d["id"]))
        convs = db.scalars(select(T.SupplierConversation).where(T.SupplierConversation.request_id == req.id)).all()
        firsts = [db.scalars(select(T.CommunicationMessage).where(T.CommunicationMessage.conversation_id == c.id, T.CommunicationMessage.direction == "outbound")
                             .order_by(T.CommunicationMessage.created_at)).first() for c in convs]
        assert all(m is not None and "BTWMarket" in m.body for m in firsts)
        # no counter-offer above the cap was ever sent
        for ev in db.scalars(select(T.NegotiationEvent).where(T.NegotiationEvent.conversation_id.in_([c.id for c in convs]))).all():
            p = (ev.payload or {}).get("proposed_unit_price")
            if p is not None and ev.allowed:
                assert Decimal(str(p)) <= Decimal("380000")
        # every decision is logged with a reason
        acts = db.scalars(select(T.AgentAction).where(T.AgentAction.request_id == req.id)).all()
        assert {"search_suppliers", "send_message", "notify_buyer"} <= {a.action for a in acts} and all(a.reason for a in acts)
    rec = _events(d, "recommendation")[-1]["rec"]
    offers = {}
    for e in d["events"]:
        if e["type"] in ("offer", "price") and e.get("unitPrice") is not None:
            offers[e["supplierId"]] = (e["unitPrice"], e.get("outside"))
    best_price, best_outside = offers[rec["best"]]
    assert best_price <= 380000 and not best_outside
    assert all(not offers[a][1] for a in rec["alternatives"])
    # the recommendation is the best overall score (price, speed, reliability, distance, deposit), not just the cheapest
    scores = rec["scores"]
    assert rec["best"] in scores and scores[rec["best"]]["total"] == max(x["total"] for x in scores.values())
    assert all(scores[a]["total"] <= scores[rec["best"]]["total"] for a in rec["alternatives"])
    assert rec["reason"]  # a plain-language "why"
    assert d["best_unit_price"] == min(p for p, out in offers.values() if not out)  # the list shows the lowest price inside limits

    r = client.post(f"/api/deals/{d['id']}/approve", json={"supplier_id": rec["best"]}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["stage"] == "ordered" and r.json()["status"] == "contract_preparation"
    # contacts unlock after the order
    c = client.get(f"/api/procurements/{d['id']}/supplier-contacts", headers=h).json()
    assert c["revealed"] is True
    # the list shows it
    assert any(x["id"] == d["id"] and x["stage"] == "ordered" for x in client.get("/api/deals", headers=h).json())


def test_clarifying_asks_only_missing_then_continues():
    h = buyer()
    d = _deal(h, "Sement M400 50 kg, 400 qop kerak")
    assert d["stage"] == "clarifying"
    ask = [e for e in d["events"] if e["type"] == "message" and e["msg"]["role"] == "agent"][-1]["msg"]["text"]
    assert "shahar" in ask and "muddat" in ask.lower() or "qachon" in ask.lower() or "Qaysi" in ask
    d = client.post(f"/api/deals/{d['id']}/messages", json={"text": "Toshkentga, 5 kun ichida, qopiga 60 000 soʻmgacha"}, headers=h).json()
    assert d["stage"] in ("awaiting_approval", "offers_ready", "negotiating"), [e for e in d["events"] if e["type"] == "message"]
    assert d["limits"]["max_unit_price"] in ("60000", "60000.00")


def test_nothing_recommended_outside_limits():
    h = buyer()
    d = _deal(h, "200 qop oliy nav un, 50 kg, 10 kun ichida Toshkentga, qopiga 250 000 soʻmgacha")
    assert d["stage"] == "offers_ready"
    assert not _events(d, "recommendation")
    assert client.post(f"/api/deals/{d['id']}/approve", json={"supplier_id": _events(d, "contacted")[0]["supplier"]["id"]},
                       headers=h).status_code in (200, 409)  # the buyer may still choose by hand; the agent never recommends


def test_create_order_needs_the_buyers_token_and_pause_blocks_side_effects():
    h = buyer()
    d = _deal(h)
    rec = _events(d, "recommendation")[-1]["rec"]
    with Session(engine()) as db:
        req = db.get(T.ProcurementRequest, __import__("uuid").UUID(d["id"]))
        conv = db.get(T.SupplierConversation, __import__("uuid").UUID(rec["best"]))
        from app.negotiation_service import current_quote
        q = current_quote(db, conv)
        with pytest.raises(ToolDenied):
            call(db, req, "create_order", "test", quotation_id=str(q.id), approval_token="forged", user_id=str(req.created_by))
        with pytest.raises(ToolDenied):
            call(db, req, "send_message", "test", conversation_id=str(conv.id), text="Hi, send your price")  # no AI disclosure
        req.paused = True
        with pytest.raises(ToolDenied):
            call(db, req, "create_order", "test", quotation_id=str(q.id), approval_token=approval_token(req.id, q.id, req.created_by),
                 user_id=str(req.created_by))
        db.rollback()
    p = client.post(f"/api/deals/{d['id']}/pause", headers=h).json()
    assert p["paused"] is True
    assert client.post(f"/api/deals/{d['id']}/cancel", headers=h).json()["stage"] == "cancelled"


def test_tenant_isolation():
    h = buyer()
    d = _deal(h)
    from app.api import auth
    auth._attempts.clear()
    r = client.post("/api/auth/register", json={"email": "other.buyer@example.com", "password": "correct-horse-1", "organization_name": "Other",
                                                "account_type": "buyer"})
    ho = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get(f"/api/deals/{d['id']}", headers=ho).status_code == 404
    assert client.post(f"/api/deals/{d['id']}/approve", json={"supplier_id": "x"}, headers=ho).status_code in (403, 404)


def test_deadline_parsed_into_limits():
    h = buyer()
    d = _deal(h)
    assert d["limits"]["latest_delivery"] == (date.today() + timedelta(days=10)).isoformat()


# ---------------- Telegram buyer chat ----------------
class FakeBot:
    def __init__(self):
        self.sent, self.answers = [], []

    def send(self, chat, text, buttons=None, url=None):
        self.sent.append((chat, text, buttons))

    def answer_callback(self, cid, text=""):
        self.answers.append(text)


def test_telegram_buyer_text_starts_deal_and_approve_button_orders():
    from app.telegram_bot import handle_update
    buyer()
    bot = FakeBot()
    with Session(engine()) as db:
        u = db.scalar(select(T.User).where(T.User.email == AGENT_BUYER))
        u.telegram_chat_id, u.telegram_state = "tg-buyer-1", None
        db.commit()
    try:
        with Session(engine()) as db:
            handle_update(db, bot, {"message": {"chat": {"id": "tg-buyer-1"}, "text": "/new " + FLOUR}})
        with Session(engine()) as db:
            u = db.scalar(select(T.User).where(T.User.email == AGENT_BUYER))
            req = db.scalar(select(T.ProcurementRequest).where(T.ProcurementRequest.created_by == u.id, T.ProcurementRequest.deal_stage.is_not(None))
                            .order_by(T.ProcurementRequest.created_at.desc()))
            assert req.deal_stage == "awaiting_approval"
            rid = str(req.id)
        # a stale chip index is refused, nothing happens
        with Session(engine()) as db:
            handle_update(db, bot, {"callback_query": {"id": "c0", "data": f"chip:{rid}:9", "message": {"chat": {"id": "tg-buyer-1"}}}})
        # another chat can't approve someone else's deal
        with Session(engine()) as db:
            handle_update(db, bot, {"callback_query": {"id": "c1", "data": f"apv:{rid}", "message": {"chat": {"id": "tg-stranger"}}}})
            assert db.get(T.ProcurementRequest, req.id).deal_stage == "awaiting_approval"
        with Session(engine()) as db:
            handle_update(db, bot, {"callback_query": {"id": "c2", "data": f"apv:{rid}", "message": {"chat": {"id": "tg-buyer-1"}}}})
        with Session(engine()) as db:
            assert db.get(T.ProcurementRequest, req.id).deal_stage == "ordered"
        assert bot.answers[-1] in ("Tasdiqlandi", "Подтверждено", "Approved")
    finally:
        with Session(engine()) as db:
            u = db.scalar(select(T.User).where(T.User.email == AGENT_BUYER))
            u.telegram_chat_id = None
            db.commit()


# ---------------- wording & matching ----------------
def test_russian_case_endings_match_the_catalog():
    from app.domain.matching import score
    assert score("Цемента М400", [], "Sement M400 50 kg цемент")[0] >= 0.5
    assert score("Муки высшего сорта", [], "Мука высшего сорта 50 кг")[0] >= 0.5


def test_messages_use_the_deals_unit_and_whole_sums():
    from app.agent.texts import city, unitize
    assert unitize("1 dona uchun 291000.00 UZS. 200 dona uchun?", "uz", "bag") == "1 qop uchun 291 000 UZS. 200 qop uchun?"
    assert "за мешок" in unitize("300000.00 UZS за единицу при объёме 200 шт.", "ru", "bag")
    assert unitize("5.10 USD per unit for 3000 units", "en", "pcs") == "5.10 USD per unit for 3000 units"
    assert city("Tashkent", "uz") == "Toshkent" and city("Tashkent", "ru") == "Ташкент"


# ---------------- Phase 2: voice, photo, lists, memory ----------------
class MediaBot(FakeBot):
    files: dict = {}

    def download(self, file_id, max_bytes=10 * 1024 * 1024):
        return self.files[file_id]


def _tg_link(chat):
    with Session(engine()) as db:
        u = db.scalar(select(T.User).where(T.User.email == AGENT_BUYER))
        u.telegram_chat_id, u.telegram_state, u.locale = chat, None, "uz"
        db.commit()


def _tg_unlink():
    with Session(engine()) as db:
        u = db.scalar(select(T.User).where(T.User.email == AGENT_BUYER))
        u.telegram_chat_id = None
        db.commit()


def _deal_count():
    with Session(engine()) as db:
        u = db.scalar(select(T.User).where(T.User.email == AGENT_BUYER))
        return len(db.scalars(select(T.ProcurementRequest.id).where(T.ProcurementRequest.created_by == u.id)).all())


def test_telegram_voice_is_transcribed_and_starts_a_deal(monkeypatch):
    from app import telegram_bot
    from app.integrations import speech
    buyer()

    class FakeSTT(speech.STT):
        name = "fake"

        def transcribe(self, audio, filename, language=None):
            assert audio == b"OGG" and language == "uz"
            return FLOUR

    monkeypatch.setattr(speech, "get_stt", lambda: FakeSTT())
    bot = MediaBot()
    bot.files = {"v1": (b"OGG", "voice/file_1.oga")}
    _tg_link("tg-voice")
    try:
        before = _deal_count()
        with Session(engine()) as db:
            telegram_bot.handle_update(db, bot, {"message": {"chat": {"id": "tg-voice"}, "voice": {"file_id": "v1"}}})
        assert any("Eshitdim" in t and "oliy nav un" in t for _, t, _ in bot.sent)
        assert _deal_count() == before + 1
    finally:
        _tg_unlink()


def test_telegram_voice_and_photo_without_provider_ask_for_text(monkeypatch):
    from app import telegram_bot
    for k in ("STT_PROVIDER", "VISION_PROVIDER"):
        monkeypatch.delenv(k, raising=False)
    buyer()
    bot = MediaBot()
    bot.files = {"v": (b"x", "voice/a.oga"), "p": (b"x", "photos/a.jpg")}
    _tg_link("tg-nokeys")
    try:
        before = _deal_count()
        with Session(engine()) as db:
            telegram_bot.handle_update(db, bot, {"message": {"chat": {"id": "tg-nokeys"}, "voice": {"file_id": "v"}}})
            telegram_bot.handle_update(db, bot, {"message": {"chat": {"id": "tg-nokeys"}, "photo": [{"file_id": "p"}]}})
        texts = [t for _, t, _ in bot.sent]
        assert "matn bilan yozing" in texts[0] and "bir qatorda" in texts[1]
        assert _deal_count() == before  # nothing guessed
    finally:
        _tg_unlink()


def test_telegram_csv_list_opens_one_deal_per_row():
    from app import telegram_bot
    buyer()
    bot = MediaBot()
    bot.files = {"d": ("Mahsulot;Miqdor;Birlik\nShakar;300;kg\nSement M400;600;qop\n".encode(), "documents/list.csv")}
    _tg_link("tg-list")
    try:
        before = _deal_count()
        with Session(engine()) as db:
            telegram_bot.handle_update(db, bot, {"message": {"chat": {"id": "tg-list"}, "document": {"file_id": "d", "file_name": "list.csv"}}})
        assert _deal_count() == before + 2
        assert "2 ta bitim" in bot.sent[-1][1]
    finally:
        _tg_unlink()


def test_spreadsheet_rows_become_requests():
    import io
    from openpyxl import Workbook
    from app.agent.files import rows_to_requests
    csv_ru = "Наименование,Кол-во,Ед.,Цена\nМука высшего сорта,200,мешок,380000\n,,,\n".encode("cp1251")
    assert rows_to_requests(csv_ru, "z.csv", "ru") == ["200 мешок Мука высшего сорта, до 380 000 сум за единицу"]
    assert rows_to_requests(b"Sement M400\t600\tqop\n", "x.tsv", "uz") == ["600 qop Sement M400"]
    wb = Workbook()
    ws = wb.active
    ws.append(["Product", "Qty", "Unit", "Max price", "Note"])
    ws.append(["LED panel 600x600", 3000, "pcs", 5.4, "white light"])
    ws.append([12345, 1, "pcs", None, None])  # a number is not a product
    buf = io.BytesIO()
    wb.save(buf)
    assert rows_to_requests(buf.getvalue(), "list.xlsx", "en") == ["3000 pcs LED panel 600x600, up to 5.4 USD per unit, white light"]


def test_extract_and_transcribe_say_when_unavailable(monkeypatch):
    for k in ("STT_PROVIDER", "VISION_PROVIDER"):
        monkeypatch.delenv(k, raising=False)
    h = buyer()
    r = client.post("/api/agent/transcribe", headers=h, files={"file": ("a.webm", b"x", "audio/webm")})
    assert r.status_code == 503
    r = client.post("/api/agent/extract", headers=h, files={"file": ("a.jpg", b"x", "image/jpeg")})
    assert r.status_code == 503
    r = client.post("/api/agent/extract", headers=h, files={"file": ("a.pdf", b"x", "application/pdf")})
    assert r.status_code == 415
    r = client.post("/api/agent/extract?language=uz", headers=h, files={"file": ("l.csv", "Mahsulot,Miqdor\nShakar,300\n".encode(), "text/csv")})
    assert r.status_code == 200 and r.json()["kind"] == "list" and r.json()["items"] == ["300 Shakar"]


def test_bulk_creates_a_deal_per_line():
    h = buyer()
    r = client.post("/api/deals/bulk", headers=h, json={"lines": ["300 kg shakar, Toshkentga", "", "600 qop sement M400"]})
    assert r.status_code == 200, r.text
    assert len(r.json()["created"]) == 2 and r.json()["failed"] == []


def _org_id():
    with Session(engine()) as db:
        u = db.scalar(select(T.User).where(T.User.email == AGENT_BUYER))
        return db.scalar(select(T.OrganizationMember.organization_id).where(T.OrganizationMember.user_id == u.id))


def test_memory_remembers_ordered_products_and_repeats_them():
    from app.agent import memory
    h = buyer()
    rid = client.post("/api/deals", headers=h, json={"text": FLOUR}).json()["id"]
    with Session(engine()) as db:
        from app.agent import orchestrator as O
        req = db.get(T.ProcurementRequest, __import__("uuid").UUID(rid))
        if req.deal_stage == "awaiting_approval":
            O.approve(db, req, req.created_by, O.recommended(db, req))
            db.commit()
    with Session(engine()) as db:
        usual = memory.usual_products(db, _org_id())
    flour = next(u for u in usual if u["orders"] >= 1 and u["last_supplier"])
    assert flour["repeat_text"]
    mem = client.get("/api/agent/memory", headers=h).json()
    assert any(u["key"] == flour["key"] for u in mem["usual"])
    r = client.post("/api/deals/reorder", headers=h, json={"key": flour["key"]})
    assert r.status_code == 200, r.text
    assert client.post(f"/api/deals/{rid}/repeat", headers=h).status_code == 200
    # forgetting hides it from suggestions; the deals stay
    client.post("/api/agent/memory/forget", headers=h, json={"key": flour["key"]})
    assert all(u["key"] != flour["key"] for u in client.get("/api/agent/memory", headers=h).json()["usual"])
    with Session(engine()) as db:
        db.get(T.Organization, _org_id()).preferences = None
        db.commit()


def test_default_limits_apply_to_new_deals():
    h = buyer()
    r = client.put("/api/agent/preferences", headers=h, json={"default_limits": {"allowed_countries": ["uz", "kz"], "max_deposit_percent": 20}})
    assert r.status_code == 200 and r.json()["default_limits"]["allowed_countries"] == ["KZ", "UZ"]
    try:
        rid = client.post("/api/deals", headers=h, json={"text": FLOUR}).json()["id"]
        with Session(engine()) as db:
            pol = db.get(T.ProcurementRequest, __import__("uuid").UUID(rid)).agent_policy or {}
        assert sorted(pol.get("allowed_countries") or []) == ["KZ", "UZ"]
        assert Decimal(str(pol.get("max_deposit_percent"))) == 20
    finally:
        with Session(engine()) as db:
            db.get(T.Organization, _org_id()).preferences = None
            db.commit()


def test_reliability_moves_toward_real_deliveries():
    from app.agent.reliability import TrackRecord, blended
    assert TrackRecord().score is None and blended(4.0, TrackRecord()) == 4.0
    bad = TrackRecord(orders=5, delivered=5, on_time=1, accepted=3, rejected=2, disputes=2)
    assert bad.score < 2.5 and blended(4.5, bad) < 3.0
    good = TrackRecord(orders=1, delivered=1, on_time=1, accepted=1)
    assert good.score == 5.0 and 4.0 < blended(4.0, good) < 4.2  # one order moves it only a little


def test_a_hand_negotiating_seller_answers_in_its_own_words():
    from app.api import auth
    auth._attempts.clear()
    h = buyer()
    s = {"Authorization": "Bearer " + client.post("/api/auth/login", json={"email": "demo.seller@example.com", "password": "demo-seller-pass-1"}).json()["token"]}
    rules = client.get("/api/seller/me", headers=s).json()["rules"]
    client.put("/api/seller/rules", headers=s, json={**rules, "auto_negotiate": False})
    try:
        client.post("/api/deals", headers=h, json={"text": FLOUR.replace("200 qop", "120 qop")})
        conv = next(x for x in client.get("/api/seller/inbox", headers=s).json() if x["request"]["quantity"] == 120 and x["status"] == "awaiting_supplier")
        assert conv["current_price"] is None and conv["ai_buyer"] and conv["currency"]
        r = client.post(f"/api/seller/conversations/{conv['id']}/reply", headers=s, json={"text": "Bera olamiz, 335 ming so'mdan, 50% oldindan"})
        assert r.status_code == 200, r.text
        assert r.json()["understood"]["action"] == "counter" and r.json()["understood"]["deposit_percent"] == "50"
        assert Decimal(r.json()["conversation"]["current_price"]) == Decimal("335000")
    finally:
        client.put("/api/seller/rules", headers=s, json=rules)
