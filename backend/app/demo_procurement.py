"""Offline procurement demo: fictional sellers with catalogs, a demo buyer, and requests that go through the
real flow (understanding → brief approval → marketplace matching → seller-agent quotes → negotiation → comparison).

    python -m app.demo_procurement           # idempotent; runs only when BUYER_DEMO_EMAIL / BUYER_DEMO_PASSWORD are set

All companies and brands here are fictional. Exchange rates are demo values marked source="demo" and are only
inserted when no rate exists (the worker replaces them with Central Bank rates when it can reach cbu.uz).
"""
from __future__ import annotations

import logging
import os
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .core import engine, hash_password
from .models import tables as T

log = logging.getLogger("demo.procurement")

DEMO_RATES = [("USD", "UZS", "12750"), ("EUR", "UZS", "13900"), ("CNY", "UZS", "1780"), ("TRY", "UZS", "372"), ("RUB", "UZS", "142")]

# (seller name, country, type, sponsored, products[(title, category, keywords, currency, list, floor, tiers, moq, lead, incoterm, attrs)])
SELLERS = [
    ("Doni Sharq Tegirmon", "UZ", "manufacturer", True, [
        ("Un oliy nav 50 kg (Мука в/с)", "Oziq-ovqat", "un muka flour oliy nav vysshiy sort 50kg qop", "UZS", "352000", "318000",
         [(100, "344000"), (500, "336000")], 20, 2, "DAP", {"grade": "oliy nav", "weight_kg": "50"}),
        ("Un 1-nav 50 kg", "Oziq-ovqat", "un muka 1 sort 50kg", "UZS", "298000", "275000", [(200, "291000")], 20, 2, "DAP", {"grade": "1-nav", "weight_kg": "50"}),
    ]),
    ("Zarafshon Agro", "UZ", "wholesaler", False, [
        ("Мука высшего сорта 50 кг", "Oziq-ovqat", "un muka flour oliy nav 50kg", "UZS", "359000", "330000", [(300, "349000")], 50, 3, "DAP",
         {"grade": "oliy nav", "weight_kg": "50"}),
        ("Kungaboqar yogʻi 5 l", "Oziq-ovqat", "yog maslo podsolnechnoe sunflower oil 5l", "UZS", "108000", "99000", [(200, "104000")], 24, 3, "DAP", {}),
    ]),
    ("Almaty Mill Trade", "KZ", "manufacturer", False, [
        ("Wheat flour premium 50 kg", "Oziq-ovqat", "flour un muka premium oliy 50kg", "USD", "26.40", "23.90", [(500, "25.60")], 200, 9, "DAP",
         {"grade": "oliy nav", "weight_kg": "50"}),
    ]),
    ("Yiwu Lumen Co.", "CN", "manufacturer", True, [
        ("LED panel 60×60, 40 W", "Elektr jihozlari", "led panel 600x600 svetilnik chiroq 40w", "USD", "6.20", "4.90", [(1000, "5.60"), (3000, "5.20")],
         300, 25, "FOB", {"power_w": "40", "size": "60×60"}),
    ]),
    ("Guangzhou Brightway Lighting", "CN", "trading_company", False, [
        ("LED panel 600x600 40W, 4000K", "Elektr jihozlari", "led panel 60x60 svetilnik 40w", "USD", "5.90", "5.10", [(2000, "5.45")], 500, 30, "FOB",
         {"power_w": "40", "size": "60×60", "color_temperature": "4000K"}),
    ]),
    ("Anatolia Tekstil", "TR", "manufacturer", False, [
        ("Paxta mato 220 g/m² (Cotton fabric)", "Toʻqimachilik", "paxta mato cotton fabric hlopok tkan", "USD", "3.80", "3.25", [(2000, "3.55")], 500, 18,
         "CIP", {"density_gsm": "220"}),
    ]),
    ("Kostanay Grain Mill", "KZ", "manufacturer", False, [
        ("Мука пшеничная высший сорт, мешок 50 кг", "Oziq-ovqat", "un muka flour oliy nav vysshiy sort 50kg qop meshok", "UZS", "362000", "347000",
         [(150, "358000")], 100, 9, "DAP", {"grade": "oliy nav", "weight_kg": "50"}),
    ]),
    ("Qoʻqon Don Mahsulotlari", "UZ", "manufacturer", False, [
        ("Un oliy nav, 50 kg qop", "Oziq-ovqat", "un oliy nav muka flour 50kg qop", "UZS", "371000", "361000", [], 20, 3, "DAP",
         {"grade": "oliy nav", "weight_kg": "50"}),
    ]),
    ("Anadolu Un Sanayi", "TR", "manufacturer", False, [
        ("Buğday unu 50 kg (wheat flour premium)", "Oziq-ovqat", "un muka flour wheat premium oliy 50kg", "USD", "31.20", "30.10", [], 100, 14, "DAP",
         {"grade": "oliy nav", "weight_kg": "50"}),
    ]),
    ("Sibirskaya Melnitsa", "RU", "manufacturer", False, [
        ("Мука высшего сорта 50 кг", "Oziq-ovqat", "muka un flour vysshiy oliy nav 50kg", "UZS", "368000", "352000", [], 400, 12, "DAP",
         {"grade": "oliy nav", "weight_kg": "50"}),
    ]),
    ("Qurilish Plus", "UZ", "authorized_distributor", False, [
        ("Sement M400 50 kg (Цемент ПЦ 400)", "Qurilish", "sement tsement cement m400 50kg", "UZS", "56000", "51000", [(400, "54000")], 40, 1, "DAP",
         {"cement_grade": "M400", "weight_kg": "50"}),
    ]),
]

CITY = {"Doni Sharq Tegirmon": "Samarqand", "Zarafshon Agro": "Navoiy", "Almaty Mill Trade": "Almaty", "Yiwu Lumen Co.": "Yiwu",
        "Guangzhou Brightway Lighting": "Guangzhou", "Anatolia Tekstil": "Bursa", "Kostanay Grain Mill": "Kostanay",
        "Qoʻqon Don Mahsulotlari": "Qoʻqon", "Anadolu Un Sanayi": "Mersin", "Sibirskaya Melnitsa": "Novosibirsk", "Qurilish Plus": "Tashkent"}

# (text, then what to do: "select" best offer, "compare" (stop at comparison), "draft" (leave unapproved))
REQUESTS = [
    ("Un oliy nav 50 kg, 300 qop. Samarqandga yetkazib berish, 10 kun ichida.", "select"),
    ("LED panel 60x60 40W, 3000 dona, Toshkentga, 30 kun ichida", "compare"),
    ("Sement M400 50 kg, 600 qop, Toshkent, 5 kun ichida", "compare"),
    ("Мне нужна хлопковая ткань 220 г/м², 4000 метров, доставка в Ташкент", "draft"),
]


def _ensure_rates(db: Session):
    if db.scalar(select(T.ExchangeRateRow).limit(1)):
        return
    now = datetime.now(timezone.utc)
    for b, q, r in DEMO_RATES:
        db.add(T.ExchangeRateRow(base=b, quote=q, rate=Decimal(r), source="demo", as_of=now))


def _ensure_sellers(db: Session):
    for i, (name, country, kind, sponsored, products) in enumerate(SELLERS):
        existing = db.scalar(select(T.Supplier).where(T.Supplier.name == name))
        if existing:
            existing.address = existing.address or f"{CITY.get(name, '')}, {country}".strip(", ")
            continue
        org = T.Organization(name=name, kind="seller", country=country, default_currency="USD" if country != "UZ" else "UZS")
        db.add(org)
        db.flush()
        # The first seller can be signed into with SELLER_DEMO_EMAIL / SELLER_DEMO_PASSWORD to try the supplier cabinet.
        se, sp = os.getenv("SELLER_DEMO_EMAIL"), os.getenv("SELLER_DEMO_PASSWORD")
        if i == 0 and se and sp:
            user = T.User(email=se.lower(), full_name=f"{name} (demo)", password_hash=hash_password(sp), locale="uz")
        else:
            email = f"seller{i + 1}@demo.btwmarket.example"
            if db.scalar(select(T.User.id).where(T.User.email == email)):  # an older demo DB with a different seller order
                email = f"seller-{os.urandom(4).hex()}@demo.btwmarket.example"
            user = T.User(email=email, full_name=f"{name} (demo)", password_hash=hash_password(os.urandom(16).hex()))
        db.add(user)
        db.flush()
        db.add(T.OrganizationMember(organization_id=org.id, user_id=user.id, role="owner"))
        plan = db.scalar(select(T.SubscriptionPlan).where(T.SubscriptionPlan.code == ("seller_pro" if sponsored else "seller_start")))
        if plan:  # sponsored ("Reklama") placement is a Pro-plan feature
            db.add(T.Subscription(organization_id=org.id, plan_id=plan.id, status="active"))
        s = T.Supplier(name=name, country=country, supplier_type=kind, organization_id=org.id, address=f"{CITY.get(name, '')}, {country}".strip(", "),
                       verification_level="business_registry_verified" if i % 2 == 0 else "unverified",
                       seller_rules={"auto_negotiate": True, "max_discount_percent": "9", "min_deposit_percent": "30",
                                     "payment_terms": "deposit, balance before shipment", "quote_valid_days": 10},
                       profile={"about": f"{name} — demo seller ({country})."})
        db.add(s)
        db.flush()
        for title, cat, kw, cur, lp, fp, tiers, moq, lead, inc, attrs in products:
            db.add(T.SellerProduct(supplier_id=s.id, title=title, category=cat, keywords=kw, currency=cur, list_price=Decimal(lp), floor_price=Decimal(fp),
                                   tiers=[{"min_qty": q, "price": p} for q, p in tiers], moq=moq, lead_days=lead, incoterm=inc, ships_from=country,
                                   attributes=attrs, is_sponsored=sponsored, is_active=True))


def run() -> None:
    email, pw = os.getenv("BUYER_DEMO_EMAIL"), os.getenv("BUYER_DEMO_PASSWORD")
    if not (email and pw):
        print("Procurement demo skipped (set BUYER_DEMO_EMAIL and BUYER_DEMO_PASSWORD)")
        return
    from fastapi.testclient import TestClient  # drive the real API so the demo uses exactly the production flow

    from .main import app

    with Session(engine()) as db:
        _ensure_rates(db)
        _ensure_sellers(db)
        db.commit()
        exists = db.scalar(select(T.User).where(T.User.email == email.lower()))
    client = TestClient(app)
    if not exists:
        r = client.post("/api/auth/register", json={"email": email, "password": pw, "full_name": "Demo xaridor",
                                                    "organization_name": "Baraka Savdo MChJ (demo)", "account_type": "buyer"})
        if r.status_code != 200:
            print(f"Procurement demo: could not create buyer ({r.status_code} {r.text[:200]})")
            return
        token = r.json()["token"]
    else:
        r = client.post("/api/auth/login", json={"email": email, "password": pw})
        if r.status_code != 200:
            print("Procurement demo: buyer exists but login failed; skipping")
            return
        token = r.json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    if client.get("/api/procurements", headers=h).json():
        print("Procurement demo: already seeded")
        return
    with Session(engine()) as db:  # the demo buyer gets the Business plan so the agent may negotiate within range
        u = db.scalar(select(T.User).where(T.User.email == email.lower()))
        m = db.scalar(select(T.OrganizationMember).where(T.OrganizationMember.user_id == u.id))
        plan = db.scalar(select(T.SubscriptionPlan).where(T.SubscriptionPlan.code == "business"))
        sub = db.scalar(select(T.Subscription).where(T.Subscription.organization_id == m.organization_id))
        if plan and sub:
            sub.plan_id = plan.id
        db.commit()
    for text, then in REQUESTS:
        r = client.post("/api/procurements", json={"text": text, "target_currency": "UZS"}, headers=h)
        if r.status_code != 200:
            log.warning("demo request failed: %s", r.text[:300])
            continue
        rid = r.json()["id"]
        if then == "draft":
            continue
        client.post(f"/api/procurements/{rid}/approve-brief", headers=h)
        client.post(f"/api/procurements/{rid}/negotiate-all?send=true", headers=h)
        comp = client.get(f"/api/procurements/{rid}/comparison", headers=h).json()
        best = (comp.get("ranking") or {}).get("highlights", {}).get("best_overall")
        if then == "select" and best:
            client.post(f"/api/procurements/{rid}/select", json={"quotation_id": best}, headers=h)
    print("Procurement demo: seeded")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run()
