"""Idempotent seed: plans & features, commission rule, currencies, countries, optional super admin.

Run: python -m app.seed
All values are editable later in the admin API — nothing here is hardcoded in business logic.
"""
from __future__ import annotations

import os
from decimal import Decimal

from sqlalchemy import select

from .core import engine, hash_password
from .models import tables as T
from sqlalchemy.orm import Session

PLANS = [
    ("free", "Free", "0", "0", 0, {"max_active_requests": {"limit": 3}, "max_agent_mode": {"mode": 3}, "ai_messages_per_month": {"limit": 50},
                                    "supplier_discovery_per_request": {"limit": 10}, "team_members": {"limit": 1}}),
    ("pro", "Pro", "49", "490", 1, {"max_active_requests": {"limit": 15}, "max_agent_mode": {"mode": 3}, "ai_messages_per_month": {"limit": 1000},
                                     "supplier_discovery_per_request": {"limit": 50}, "team_members": {"limit": 3}, "logistics_comparison": {"enabled": True}}),
    ("business", "Business / VIP", "199", "1990", 2, {"max_active_requests": {"limit": 100}, "max_agent_mode": {"mode": 5},
                                                      "ai_messages_per_month": {"limit": 10000}, "team_members": {"limit": 20},
                                                      "advanced_verification": {"enabled": True}, "analytics": {"enabled": True}}),
    ("enterprise", "Enterprise", "0", "0", 3, {"max_agent_mode": {"mode": 5}, "api_access": {"enabled": True}, "custom": {"enabled": True}}),
    # supplier tiers (code prefix "seller_" = supplier audience)
    ("seller_start", "Start", "0", "0", 10, {"catalog_limit": {"limit": 50}, "auto_negotiation": {"enabled": True}}),
    ("seller_growth", "Growth", "29", "290", 11, {"catalog_limit": {"limit": None}, "auto_negotiation": {"enabled": True},
                                                  "early_access": {"enabled": True}, "analytics": {"enabled": True}}),
    ("seller_pro", "Pro", "99", "990", 12, {"catalog_limit": {"limit": None}, "auto_negotiation": {"enabled": True}, "early_access": {"enabled": True},
                                            "analytics": {"enabled": True}, "promotion": {"enabled": True}, "account_manager": {"enabled": True}}),
]
CURRENCIES = [("UZS", "Uzbek som"), ("USD", "US dollar"), ("EUR", "Euro"), ("CNY", "Chinese yuan"), ("TRY", "Turkish lira"),
              ("RUB", "Russian ruble"), ("INR", "Indian rupee"), ("AED", "UAE dirham"), ("PLN", "Polish zloty")]
COUNTRIES = [("UZ", "Uzbekistan", True), ("CN", "China", False), ("TR", "Türkiye", False), ("IN", "India", False), ("DE", "Germany", False),
             ("PL", "Poland", False), ("IT", "Italy", False), ("AE", "United Arab Emirates", False), ("RU", "Russia", False)]


def run():
    with Session(engine()) as db:
        for code, name, pm, py, order, feats in PLANS:
            p = db.scalar(select(T.SubscriptionPlan).where(T.SubscriptionPlan.code == code))
            if not p:
                p = T.SubscriptionPlan(code=code, name=name, price_monthly=Decimal(pm), price_yearly=Decimal(py), sort_order=order)
                db.add(p)
                db.flush()
                for k, v in feats.items():
                    db.add(T.PlanFeature(plan_id=p.id, key=k, value=v))
        for code, name in CURRENCIES:
            if not db.get(T.Currency, code):
                db.add(T.Currency(code=code, name=name))
        for code, name, dest in COUNTRIES:
            if not db.get(T.Country, code):
                db.add(T.Country(code=code, name=name, is_destination=dest))
        if not db.scalar(select(T.CommissionRuleRow)):
            db.add(T.CommissionRuleRow(percent=Decimal("3.0"), currency="USD"))
            db.add(T.CommissionRuleRow(percent=Decimal("2.0"), currency="USD", plan_code="business"))
        email, pw = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
        if email and pw and not db.scalar(select(T.User).where(T.User.email == email.lower())):
            db.add(T.User(email=email.lower(), full_name="Super Admin", password_hash=hash_password(pw), platform_role="super_admin"))
        db.commit()
    print("Seed complete")


if __name__ == "__main__":
    run()
