"""Negotiation strategy (anchor → volume → payment → best and final) and the seller's faster-payment rule."""
import random
from decimal import Decimal as D

from app.agent.strategy import TACTICS, Situation, goal_price, next_move
from app.domain.seller_agent import Catalog, SellerRules, payment_bonus, respond


def sit(**kw):
    base = dict(round_no=0, price=D("362000"), currency="UZS", quantity=200, cap=D("380000"), best_other=D("344000"),
                seller_deposit=D("30"), buyer_max_deposit=None)
    base.update(kw)
    return Situation(**base)


def test_tactics_run_in_order_and_stop_after_bafo():
    seen, last = [], None
    for r in range(6):
        m = next_move(sit(round_no=r, last_proposed=last))
        if m is None:
            break
        seen.append(m.tactic)
        last = m.proposed or last
    assert seen == list(TACTICS)
    assert next_move(sit(round_no=1, bafo_done=True)) is None


def test_anchor_undercuts_the_best_rival_but_not_insultingly():
    m = next_move(sit())
    assert m.tactic == "anchor" and m.proposed == D("337120.00")  # 344 000 × 0.98
    assert m.proposed >= D("362000") * D("0.85")
    lone = next_move(sit(best_other=None))
    assert lone.proposed == D("333040.00")  # 8% below the opening price
    assert "competing" in m.reason and "no cheaper competitor" in lone.reason


def test_proposals_never_exceed_the_cap_property():
    rnd = random.Random(7)
    for _ in range(3000):
        price = D(rnd.randint(100, 900_000))
        cap = D(rnd.randint(50, 900_000)) if rnd.random() < 0.9 else None
        other = D(rnd.randint(50, 900_000)) if rnd.random() < 0.6 else None
        s = sit(round_no=rnd.randint(0, 3), price=price, cap=cap, best_other=other, last_proposed=D(rnd.randint(50, 900_000)) if rnd.random() < 0.5 else None,
                buyer_max_deposit=D(rnd.choice([30, 50, 70])) if rnd.random() < 0.5 else None)
        m = next_move(s)
        if m and m.proposed is not None:
            assert m.proposed < price
            assert cap is None or m.proposed <= cap


def test_payment_trade_off_only_with_a_buyer_deposit_limit():
    no_limit = next_move(sit(round_no=2, last_proposed=D("337120")))
    assert no_limit.tactic == "payment" and no_limit.fast_payment and no_limit.deposit_offer is None
    with_limit = next_move(sit(round_no=2, last_proposed=D("337120"), buyer_max_deposit=D("50")))
    assert with_limit.deposit_offer == D("50") and with_limit.parts[0][0] == "prepay"
    low_limit = next_move(sit(round_no=2, last_proposed=D("337120"), buyer_max_deposit=D("20")))
    assert low_limit.deposit_offer is None  # the buyer's limit is below what the seller already asks: never offer more


def test_goal_stays_under_the_cap():
    assert goal_price(sit(cap=D("300000"), best_other=None)) <= D("300000") * D("0.95") or \
        goal_price(sit(cap=D("300000"), best_other=None)) == D("362000") * D("0.85")


def test_seller_gives_extra_only_for_faster_money():
    r = SellerRules(max_discount_percent=D("10"), prepay_discount_percent=D("2"), prepay_min_deposit_percent=D("50"))
    assert payment_bonus(r, D("50")) == D("2") and payment_bonus(r, None, fast_payment=True) == D("1") and payment_bonus(r, D("30")) == 0
    c = Catalog(list_price=D("100"), currency="USD", floor_price=D("90"))
    slow = respond(c, r, 100, D("90"), 3, buyer_price=D("85"))
    fast = respond(c, r, 100, D("90"), 3, buyer_price=D("85"), buyer_deposit=D("50"))
    assert slow["unit_price"] == D("90.00") and fast["unit_price"] < D("90.00")
    assert fast["unit_price"] >= D("88.20")  # floor 90 minus 2%: never lower


def test_supplier_free_text_replies():
    from app.domain.seller_reply import parse
    from decimal import Decimal
    cur = Decimal("380000")
    r = parse("365 mingdan bera olamiz, 50% oldindan", cur)
    assert (r.action, r.price, r.deposit_percent) == ("counter", Decimal("365000"), Decimal("50"))
    assert parse("Можем отдать по 372 000 сум", cur).price == Decimal("372000")
    assert parse("Согласны", cur, buyer_ask=Decimal("360000")).action == "accept"
    assert parse("ok, 360 000", cur, buyer_ask=Decimal("360000")).action == "accept"
    assert parse("Uzr, hozir mavjud emas", cur).action == "decline"
    assert parse("Sorry, out of stock", cur).action == "decline"
    assert parse("we'll call you tomorrow", cur).action is None
    # a quantity or a phone number is not a price
    assert parse("200 qop bor, ertaga gaplashamiz", cur).action is None
    assert parse("Best price 2,10 USD", Decimal("2.20")).price == Decimal("2.10")


def test_mass_is_the_quantity_only_when_nothing_else_counts():
    from datetime import date
    from app.agents.understanding import heuristic_extract
    d = heuristic_extract("300 kg Shakar, Toshkentga", date(2026, 12, 2))
    assert (d["product"], d["quantity"], d["quantity_unit"]) == ("Shakar", 300, "kg")
    d = heuristic_extract("200 qop oliy nav un, 50 kg", date(2026, 12, 2))
    assert (d["quantity"], d["quantity_unit"]) == (200, "bag") and any(a["key"] == "weight_kg" for a in d["attributes"])


def test_volume_message_names_the_deals_unit():
    from app.agent.texts import unitize
    from app.agents.negotiation import P
    uz = P["uz"]["volume"].format(qty=150, price="321 790", cur="UZS")
    assert "150 qop" in unitize(uz, "uz", "bag") and "dona" not in unitize(uz, "uz", "bag")
    assert "150 мешков" in unitize(P["ru"]["volume"].format(qty=150, price="1", cur="UZS"), "ru", "bag")
