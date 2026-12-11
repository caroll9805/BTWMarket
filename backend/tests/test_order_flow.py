"""Phase 3: the whole order after selection — contract, both signatures, admin verification, payment, logistics,
shipment, acceptance — plus contacts reveal, subscriptions and supplier plan limits (SQLite, no network)."""
import os
import tempfile

import pytest

pytest.importorskip("fastapi")

if "DATABASE_URL" not in os.environ:
    _tmp = tempfile.mkdtemp()
    os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/order.db"
    os.environ["STORAGE_DIR"] = f"{_tmp}/uploads"
os.environ["LLM_PROVIDER"] = "none"
os.environ["BUYER_DEMO_EMAIL"] = "demo.buyer@example.com"
os.environ["BUYER_DEMO_PASSWORD"] = "demo-buyer-pass-1"
os.environ["SELLER_DEMO_EMAIL"] = "demo.seller@example.com"
os.environ["SELLER_DEMO_PASSWORD"] = "demo-seller-pass-1"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import demo_procurement, seed  # noqa: E402
from app.core import engine, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import tables as T  # noqa: E402

client = TestClient(app)
PDF = b"%PDF-1.4\n% signed\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


@pytest.fixture(scope="module", autouse=True)
def demo():
    T.Base.metadata.create_all(engine())
    seed.run()
    demo_procurement.run()
    with Session(engine()) as db:
        if not db.scalar(select(T.User).where(T.User.email == "ops@example.com")):
            db.add(T.User(email="ops@example.com", full_name="Ops", password_hash=hash_password("correct-horse-1"), platform_role="super_admin"))
            db.commit()


def login(email, pw):
    from app.api import auth
    auth._attempts.clear()
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def buyer():
    return login("demo.buyer@example.com", "demo-buyer-pass-1")


def seller():
    return login("demo.seller@example.com", "demo-seller-pass-1")


def ops():
    return login("ops@example.com", "correct-horse-1")


def flour_id(h):
    return next(r["id"] for r in client.get("/api/buyer/requests", headers=h).json() if r["product"] == "Un oliy nav")


def status(h, rid):
    return client.get(f"/api/procurements/{rid}", headers=h).json()["status"]


def test_full_order_execution():
    h, s, a = buyer(), seller(), ops()
    rid = flour_id(h)
    assert status(h, rid) == "contract_preparation"

    # contacts stay hidden for an unselected path, then unlock with the order
    c = client.get(f"/api/procurements/{rid}/supplier-contacts", headers=h).json()
    assert c["revealed"] is True and c["name"]

    k = client.post(f"/api/procurements/{rid}/contract", json={}, headers=h).json()
    assert k["version"] == 1 and len(k["sha256"]) == 64 and "SUPPLY CONTRACT" in k["content_md"]
    assert client.post(f"/api/contracts/{k['contract_id']}/approve", headers=h).json()["status"] == "buyer_approved"
    assert status(h, rid) == "awaiting_signature"

    r = client.post(f"/api/contracts/{k['contract_id']}/signatures/buyer", files={"file": ("b.pdf", PDF, "application/pdf")}, headers=h)
    assert r.status_code == 200, r.text
    # the selected supplier (Almaty Mill, not the demo seller) — sign as buyer-uploaded supplier copy
    r = client.post(f"/api/contracts/{k['contract_id']}/signatures/supplier", files={"file": ("s.pdf", PDF, "application/pdf")}, headers=h)
    assert r.status_code == 200
    q = client.get("/api/admin/contracts/pending-signatures", headers=a).json()
    assert any(x["contract_id"] == k["contract_id"] and x["parties_uploaded"] == ["buyer", "supplier"] for x in q)
    assert client.post(f"/api/admin/contracts/{k['contract_id']}/verify-signatures", headers=a).json()["status"] == "signed"
    assert status(h, rid) == "awaiting_payment"

    opts = client.get("/api/billing/payment-options", headers=h).json()
    assert [o["status"] for o in opts if o["code"] == "manual_bank_transfer"] == ["available"]
    assert {o["code"] for o in opts if o["status"] == "coming_soon"} == {"escrow", "deferred", "btw_logistics"}

    p = client.post(f"/api/procurements/{rid}/payments", headers={**h, "Idempotency-Key": "pay-flour-1"}).json()
    assert p["status"] in ("requires_action", "pending", "awaiting_transfer") or p["payment_id"]
    again = client.post(f"/api/procurements/{rid}/payments", headers={**h, "Idempotency-Key": "pay-flour-1"}).json()
    assert again["payment_id"] == p["payment_id"]  # refresh-safe
    assert client.post(f"/api/payments/{p['payment_id']}/proof", files={"file": ("t.pdf", PDF, "application/pdf")}, headers=h).json()["status"] == "proof_uploaded"
    pay = next(x for x in client.get("/api/admin/payments", headers=a).json() if x["id"] == p["payment_id"])
    r = client.post(f"/api/admin/payments/{p['payment_id']}/confirm", json={"bank_reference": "BANK-778", "amount_received": pay["amount"]}, headers=a)
    assert r.status_code == 200, r.text
    assert status(h, rid) == "payment_confirmed"

    lq = client.post(f"/api/procurements/{rid}/logistics-quotes", json={"option": "supplier", "mode": "road", "transit_days": 6,
                                                                         "components": [{"component": "international_freight", "amount": "450", "currency": "USD", "status": "confirmed"}]},
                     headers=h).json()
    sid = client.post(f"/api/logistics-quotes/{lq['logistics_quote_id']}/select", headers=h).json()["shipment_id"]
    for st in ("pickup_confirmed", "in_transit", "arrived", "delivered"):
        r = client.post(f"/api/admin/shipments/{sid}/events", json={"status": st, "location": "Samarkand" if st == "delivered" else "Almaty"}, headers=a)
        assert r.status_code == 200, (st, r.text)
    assert status(h, rid) == "delivered"
    assert len(client.get(f"/api/procurements/{rid}/shipment", headers=h).json()["events"]) == 4
    assert client.post(f"/api/procurements/{rid}/delivery-confirmation", json={"accepted": True, "quantity_received": 300}, headers=h).json()["status"] == "completed"
    del s


def test_contacts_hidden_before_order():
    h = buyer()
    led = next(r["id"] for r in client.get("/api/buyer/requests", headers=h).json() if r["product"] == "LED panel")
    assert client.get(f"/api/procurements/{led}/supplier-contacts", headers=h).status_code == 409  # nothing selected yet


def test_buyer_subscription_upgrade_needs_payment():
    h, a = buyer(), ops()
    plans = client.get("/api/billing/plans", headers=h).json()
    assert {p["code"] for p in plans} >= {"free", "pro", "business"} and all(p["audience"] == "buyer" for p in plans)
    sub = client.post("/api/billing/subscription", json={"plan_code": "pro", "period": "yearly"}, headers=h).json()
    assert sub["plan_code"] == "business" and sub["pending"]["plan_code"] == "pro" and sub["pending"]["reference"].startswith("SUB-")
    assert client.post("/api/billing/subscription", json={"plan_code": "seller_pro"}, headers=h).status_code == 404  # wrong audience
    pend = next(x for x in client.get("/api/admin/billing/pending", headers=a).json() if x["reference"] == sub["pending"]["reference"])
    assert client.post(f"/api/admin/billing/{pend['id']}/confirm", headers=a).json()["status"] == "active"
    now = client.get("/api/billing/subscription", headers=h).json()
    assert now["plan_code"] == "pro" and now["pending"] is None and now["current_period_end"]


def test_seller_plans_and_promotion():
    s = seller()
    # the demo seller has sponsored listings, so it is on Pro (promotion is a Pro feature)
    sub = client.get("/api/billing/subscription", headers=s).json()
    assert sub["audience"] == "seller" and sub["plan_code"] == "seller_pro" and sub["usage"]["products"] == 2
    pid = client.get("/api/seller/products", headers=s).json()[0]["id"]
    assert client.put(f"/api/seller/products/{pid}/promote", json={"promoted": True}, headers=s).status_code == 200
    # a fresh seller registers on Start: catalog of 50, no promotion
    from app.api import auth
    auth._attempts.clear()
    r = client.post("/api/auth/register", json={"email": "new.seller@example.com", "password": "correct-horse-1", "organization_name": "New Mill", "account_type": "seller"})
    hn = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/billing/subscription", headers=hn).json()["plan_code"] == "seller_start"
    np = client.post("/api/seller/products", json={"title": "Un 1-nav 25 kg", "list_price": 150000, "currency": "UZS"}, headers=hn).json()
    assert client.put(f"/api/seller/products/{np['id']}/promote", json={"promoted": True}, headers=hn).status_code == 402


def test_seller_sees_won_contract_and_signs():
    h, s = buyer(), seller()
    # a new flour request; the buyer picks the demo seller's (Doni Sharq Tegirmon) offer
    rid = client.post("/api/procurements", json={"text": "Un oliy nav 50 kg, 100 qop, Samarqandga, 10 kun ichida"}, headers=h).json()["id"]
    client.post(f"/api/procurements/{rid}/approve-brief", headers=h)
    comp = client.get(f"/api/procurements/{rid}/comparison", headers=h).json()
    qid = next(k for k, d in comp["details"].items() if d["supplier"]["name"] == "Doni Sharq Tegirmon")
    assert client.post(f"/api/procurements/{rid}/select", json={"quotation_id": qid}, headers=h).status_code == 200
    k = client.post(f"/api/procurements/{rid}/contract", json={}, headers=h).json()

    mine = client.get("/api/seller/contracts", headers=s).json()
    row = next(x for x in mine if x["contract_id"] == k["contract_id"])
    assert row["status"] == "draft" and row["buyer_contacts"]["email"] == "demo.buyer@example.com"  # contacts after the order
    assert client.post(f"/api/seller/contracts/{k['contract_id']}/signature", files={"file": ("s.pdf", PDF, "application/pdf")}, headers=s).status_code == 409

    client.post(f"/api/contracts/{k['contract_id']}/approve", headers=h)
    r = client.post(f"/api/seller/contracts/{k['contract_id']}/signature", files={"file": ("s.pdf", PDF, "application/pdf")}, headers=s)
    assert r.status_code == 200, r.text
    row = next(x for x in client.get("/api/seller/contracts", headers=s).json() if x["contract_id"] == k["contract_id"])
    assert row["status"] == "supplier_accepted" and row["my_signature"] == "pending_review"
    # another seller cannot touch it
    other = client.post("/api/auth/register", json={"email": "other.seller@example.com", "password": "correct-horse-1", "organization_name": "Other", "account_type": "seller"})
    ho = {"Authorization": f"Bearer {other.json()['token']}"}
    assert client.post(f"/api/seller/contracts/{k['contract_id']}/signature", files={"file": ("s.pdf", PDF, "application/pdf")}, headers=ho).status_code == 404
