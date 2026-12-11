"""Buyer workspace: multilingual request parsing, demo marketplace flow, dashboard savings, orders (SQLite, no network)."""
import os
import tempfile
from datetime import date

import pytest

pytest.importorskip("fastapi")

if "DATABASE_URL" not in os.environ:
    _tmp = tempfile.mkdtemp()
    os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/buyer.db"
    os.environ["STORAGE_DIR"] = f"{_tmp}/uploads"
os.environ["LLM_PROVIDER"] = "none"
os.environ["BUYER_DEMO_EMAIL"] = "demo.buyer@example.com"
os.environ["BUYER_DEMO_PASSWORD"] = "demo-buyer-pass-1"
os.environ["SELLER_DEMO_EMAIL"] = "demo.seller@example.com"
os.environ["SELLER_DEMO_PASSWORD"] = "demo-seller-pass-1"

from fastapi.testclient import TestClient  # noqa: E402

from app import demo_procurement, seed  # noqa: E402
from app.agents.understanding import heuristic_extract  # noqa: E402
from app.core import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import tables as T  # noqa: E402

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def demo():
    T.Base.metadata.create_all(engine())
    seed.run()
    demo_procurement.run()


def login(email, pw):
    from app.api import auth
    auth._attempts.clear()
    r = client.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


@pytest.mark.parametrize("text,product,qty,unit,city,days", [
    ("Un oliy nav 50 kg, 300 qop. Samarqandga yetkazib berish, 10 kun ichida.", "Un oliy nav", 300, "bag", "Samarkand", 10),
    ("LED panel 60x60 40W, 3000 dona, Toshkentga, 30 kun ichida", "LED panel", 3000, "pcs", "Tashkent", 30),
    ("Мне нужна хлопковая ткань 220 г/м², 4000 метров, доставка в Ташкент", "Хлопковая ткань", 4000, "m", "Tashkent", None),
    ("Цемент М400, 40 тонн, Самарканд, за 5 дней", "Цемент М400", 40, "t", "Samarkand", 5),
    ("need 300 office chairs to Bukhara within 30 days", "Office chairs", 300, "pcs", "Bukhara", 30),
])
def test_parser_multilingual(text, product, qty, unit, city, days):
    d = heuristic_extract(text, date(2026, 12, 1))
    assert (d["product"], d["quantity"], d["quantity_unit"], d["destination_city"]) == (product, qty, unit, city)
    assert d["required_arrival"] == (None if days is None else date.fromordinal(date(2026, 12, 1).toordinal() + days).isoformat())


def test_parser_pack_size_is_an_attribute_not_the_quantity():
    d = heuristic_extract("Un oliy nav 50 kg, 300 qop", date(2026, 12, 1))
    attrs = {a["key"]: a["value"] for a in d["attributes"]}
    assert d["quantity"] == 300 and attrs == {"grade": "oliy nav", "weight_kg": "50"}


def test_dashboard_and_orders():
    h = login("demo.buyer@example.com", "demo-buyer-pass-1")
    d = client.get("/api/buyer/dashboard", headers=h).json()
    assert d["currency"] == "UZS"
    assert int(d["saved_total"]) > 0  # the flour order was negotiated down before selection
    assert d["awaiting_selection"] == 2 and d["drafts"] == 1 and d["orders_in_progress"] == 1
    flour = next(r for r in d["requests"] if r["product"] == "Un oliy nav")
    assert flour["status"] == "contract_preparation" and flour["offers"] >= 3 and flour["best"]["status"] == "selected"
    orders = client.get("/api/buyer/orders", headers=h).json()
    assert len(orders) == 1 and orders[0]["saved_percent"] > 0 and orders[0]["quantity"] == 300


def test_comparison_ranks_after_negotiation():
    h = login("demo.buyer@example.com", "demo-buyer-pass-1")
    led = next(r for r in client.get("/api/buyer/requests", headers=h).json() if r["product"] == "LED panel")
    comp = client.get(f"/api/procurements/{led['id']}/comparison", headers=h).json()
    assert len(comp["ranking"]["ranked"]) == 2 and comp["ranking"]["highlights"]["best_overall"]


def test_demo_seller_cabinet():
    h = login("demo.seller@example.com", "demo-seller-pass-1")
    me = client.get("/api/seller/me", headers=h).json()
    assert me["name"] == "Doni Sharq Tegirmon"
    inbox = client.get("/api/seller/inbox", headers=h).json()
    assert inbox and all("floor" not in str(x).lower() for x in inbox)  # buyer limits never leak to sellers
    assert client.get("/api/seller/stats", headers=h).json()["products"] == 2


def test_organization_update():
    h = login("demo.buyer@example.com", "demo-buyer-pass-1")
    r = client.put("/api/buyer/organization", json={"name": "Baraka Savdo MChJ", "tax_id": "305123456", "default_currency": "UZS", "country": "UZ"}, headers=h)
    assert r.status_code == 200 and client.get("/api/buyer/organization", headers=h).json()["tax_id"] == "305123456"


def test_catalog_matching_ignores_apostrophe_style_and_script():
    from app.domain.matching import rank_products
    prods = [("oil", "Kungaboqar yogʻi 5 l sunflower oil"), ("flour", "Мука высшего сорта 50 кг")]
    assert rank_products("Kungaboqar yog'i", [], prods)[0][0] == "oil"  # ASCII ' vs Uzbek ʻ
    assert rank_products("Мука в/с", [], prods)[0][0] == "flour"
