"""Monitor end-to-end: demo ingest → detection → API, role checks and exports (SQLite, no network)."""
import os
import tempfile

import pytest

pytest.importorskip("sklearn")

if "DATABASE_URL" not in os.environ:
    _tmp = tempfile.mkdtemp()
    os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/monitor.db"
    os.environ["STORAGE_DIR"] = f"{_tmp}/uploads"
os.environ["LLM_PROVIDER"] = "none"
os.environ["MONITOR_DEMO_DAYS"] = "130"

from datetime import date  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core import engine, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import tables as T  # noqa: E402
from app.monitor import seed as mseed  # noqa: E402
from app.monitor.models import MonitorCase  # noqa: E402

client = TestClient(app)
TODAY = date(2026, 11, 30)


@pytest.fixture(scope="module", autouse=True)
def demo():
    T.Base.metadata.create_all(engine())
    with Session(engine()) as db:
        mseed.reset(db)
        run = mseed.refresh(db, today=TODAY, notify=False)
        assert run.status == "ok", run.error
        for email, role in (("reg@example.com", "regulator"), ("root@example.com", "super_admin")):
            if not db.scalar(select(T.User).where(T.User.email == email)):
                db.add(T.User(email=email, full_name=role, password_hash=hash_password("correct-horse-1"), platform_role=role))
        db.commit()


def login(email):
    from app.api import auth
    auth._attempts.pop("login:" + email, None)
    r = client.post("/api/auth/login", json={"email": email, "password": "correct-horse-1"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_detects_planted_scenarios():
    with Session(engine()) as db:
        found = {(c.kind, c.product_slug, c.region_code) for c in db.scalars(select(MonitorCase))}
    assert ("coordinated", "flour-premium-50kg", "UZ-SA") in found
    assert ("coordinated", "paracetamol-500-10", "UZ-FA") in found
    assert ("fake_discount", "sunflower-oil-1l", "UZ-TK") in found
    assert ("seller_outlier", "beef-1kg", "UZ-NW") in found
    assert ("regional_gap", "cement-m400-50kg", "UZ-QR") in found
    # no false alarms on the untouched markets
    assert all(k[1] in {"flour-premium-50kg", "paracetamol-500-10", "sunflower-oil-1l", "beef-1kg", "cement-m400-50kg"} for k in found), found


def test_rerun_is_idempotent():
    with Session(engine()) as db:
        before = len(db.scalars(select(MonitorCase)).all())
        run = mseed.refresh(db, today=TODAY, notify=False)
        db.commit()
        assert run.stats["cases"]["new"] == 0
        assert len(db.scalars(select(MonitorCase)).all()) == before


def test_roles():
    from app.api import auth
    auth._attempts.clear()  # other test modules share the TestClient's IP for the registration rate limit
    assert client.get("/api/monitor/overview").status_code == 401
    r = client.post("/api/auth/register", json={"email": "shop@example.com", "password": "correct-horse-1", "organization_name": "Shop"})
    buyer = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/monitor/overview", headers=buyer).status_code == 403
    reg = login("reg@example.com")
    assert client.get("/api/monitor/overview", headers=reg).status_code == 200
    assert client.get("/api/monitor/sources", headers=reg).status_code == 403  # admin only
    assert client.get("/api/monitor/sources", headers=login("root@example.com")).status_code == 200


def test_dashboard_endpoints():
    h = login("reg@example.com")
    ov = client.get("/api/monitor/overview", headers=h).json()
    assert ov["index"]["value"] > 90 and ov["counts"]["critical"] >= 2 and ov["products"] == 10 and ov["regions"] == 14
    idx = client.get("/api/monitor/index", params={"region": "UZ-SA", "days": 90}, headers=h).json()
    assert idx["series"][0]["value"] == pytest.approx(100) and abs(sum(w["weight"] for w in idx["weights"]) - 1) < 1e-3
    prods = client.get("/api/monitor/products", headers=h).json()
    flour = next(p for p in prods if p["slug"] == "flour-premium-50kg")
    assert flour["status"] == "critical" and len(flour["spark"]) == 30
    regs = client.get("/api/monitor/regions", params={"product": "cement-m400-50kg"}, headers=h).json()
    assert next(r for r in regs if r["code"] == "UZ-QR")["gap_pct"] > 15
    assert len(client.get("/api/monitor/index/regions", headers=h).json()) == 14
    assert client.get("/api/monitor/products/flour-premium-50kg", params={"region": "UZ-SA"}, headers=h).json()["series"]


def test_case_flow_and_exports():
    h = login("reg@example.com")
    cases = client.get("/api/monitor/cases", params={"severity": "critical"}, headers=h).json()
    flour = next(c for c in cases if c["product_slug"] == "flour-premium-50kg")
    assert "Samarqand" in flour["summary_uz"] and "Самарканде" in flour["summary_ru"] and "Samarkand" in flour["summary_en"]
    d = client.get(f"/api/monitor/cases/{flour['id']}", headers=h).json()
    assert d["market"] and sum(s["flagged"] for s in d["sellers"]) == 4
    r = client.patch(f"/api/monitor/cases/{flour['id']}", json={"status": "investigating", "note": "Soʻrov yuborildi"}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "investigating" and r.json()["notes"][-1]["status"] == "investigating"
    pdf = client.get(f"/api/monitor/cases/{flour['id']}/report.pdf", params={"lang": "ru"}, headers=h)
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    xl = client.get("/api/monitor/reports/cases.xlsx", headers=h)
    assert xl.status_code == 200 and xl.content[:2] == b"PK"
    assert client.get("/api/monitor/reports/index.xlsx", headers=h).content[:2] == b"PK"


def test_match_endpoint_and_public_stats():
    h = login("reg@example.com")
    m = client.post("/api/monitor/match", json={"title": "Мука в/с 50кг"}, headers=h).json()
    assert m["product_slug"] == "flour-premium-50kg" and m["normalized"] == "un oliy 50 kg"
    rej = client.get("/api/monitor/listings", params={"status": "rejected"}, headers=h).json()
    assert rej and all(x["product_slug"] is None for x in rej)
    s = client.get("/api/monitor/public/stats").json()
    assert s["products"] == 10 and s["observations"] > 50_000 and s["open_cases"] >= 5
