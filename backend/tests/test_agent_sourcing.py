"""Sourcing quality: multi-criteria offer scoring with a plain "why", the supplier's own language, canonical units when
an LLM reads the request, staple-goods matching across uz/ru/en, and web discovery of manufacturers and dealers
(saved and shown, contacted by email only when the buyer asks)."""
from datetime import date
from decimal import Decimal

from app.agent import scoring, texts
from app.agent.scoring import Offer
from app.agents.understanding import _reconcile, _respell, heuristic_extract, norm_unit
from app.domain.matching import score as match_score

# the shared app + demo data from the agent tests (same module-level DB, buyer helper and fixtures)
from tests.test_agent import FLOUR, _deal, _events, buyer, client, demo  # noqa: F401


def _offer(key, price, days, **kw):
    base = dict(margin=None, reliability=0.4, local=True, deposit=30.0, preferred=False)
    return Offer(key=key, price=Decimal(price), days=days, **{**base, **kw})


def test_a_local_fast_preferred_offer_beats_a_slightly_cheaper_risky_one():
    ranked = scoring.score([
        _offer("almaty", "309698", 9, margin=1, local=False),
        _offer("doni", "329868", 2, margin=8, preferred=True),
        _offer("kostanay", "343872", 9, margin=1, local=False, deposit=50),
    ])
    assert ranked[0].offer.key == "doni"
    assert {"speed", "local", "preferred"} <= set(ranked[0].strengths)
    why = texts.why(ranked, {"almaty": "Almaty Mill", "doni": "Doni Sharq", "kostanay": "Kostanay"}, "UZS", "uz")
    assert why.startswith("Sababi:") and "Almaty Mill" in why and "6% arzonroq" in why and "chet eldan" in why


def test_the_why_names_an_unverified_web_company():
    ranked = scoring.score([_offer("web", "268000", 3), _offer("doni", "274860", 2, preferred=True)])
    why = texts.why(ranked, {"web": "Brand Factory", "doni": "Doni Sharq"}, "UZS", "uz")
    assert ranked[0].offer.key == "doni" and "tekshirilmagan" not in why  # both on the platform: no off-platform remark
    ranked = scoring.score([_offer("web", "268000", 3, on_platform=False), _offer("doni", "274860", 2, preferred=True)])
    assert "tekshirilmagan" in texts.why(ranked, {"web": "Brand Factory", "doni": "Doni Sharq"}, "UZS", "uz")


def test_price_still_wins_when_everything_else_is_equal():
    ranked = scoring.score([_offer("a", "100", 3), _offer("b", "90", 3)])
    assert ranked[0].offer.key == "b" and ranked[0].strengths == ["price"]


def test_equal_factors_are_not_cited_as_strengths():
    ranked = scoring.score([_offer("a", "100", 9), _offer("b", "95", 9)])
    assert ranked[0].strengths == ["price"]  # both take 9 days and are local: neither is "fastest" or "local" by contrast


def test_buyer_can_tilt_towards_price_or_speed():
    cheap_slow, dear_fast = _offer("cheap", "90", 12), _offer("fast", "100", 2)
    assert scoring.score([cheap_slow, dear_fast], scoring.weights_for(["fastest"]))[0].offer.key == "fast"
    assert scoring.score([cheap_slow, dear_fast], scoring.weights_for(["eng arzon"]))[0].offer.key == "cheap"


def test_rfq_goes_out_in_the_suppliers_language():
    from app.agent.orchestrator import supplier_lang
    from app.models import tables as T
    assert supplier_lang(T.Supplier(name="a", country="KZ", profile={}), "uz") == "ru"
    assert supplier_lang(T.Supplier(name="a", country="TR", profile={}), "uz") == "en"
    assert supplier_lang(T.Supplier(name="a", country="UZ", profile={}), "ru") == "ru"
    assert supplier_lang(T.Supplier(name="a", country="CN", profile={"language": "ru"}), "uz") == "ru"


def test_llm_units_are_reconciled_with_what_the_buyer_wrote():
    h = heuristic_extract("200 qop bug'doy uni kerak, 50 kg li", date(2026, 12, 3))
    assert _reconcile({"product": "bug'doy uni", "quantity": 200, "quantity_unit": "pcs"}, h)["quantity_unit"] == "bag"
    assert _reconcile({"product": "x", "quantity": 0, "quantity_unit": "bags"}, h)["quantity"] == 200
    assert norm_unit("мешок") == "bag" and norm_unit("tonna") == "t" and norm_unit("weird") is None
    assert _respell("bug'day uni", "200 qop bug'doy uni kerak") == "bug'doy uni"  # the buyer's spelling, not the LLM's
    assert _respell("wheat flour", "need flour") == "wheat flour"


def test_staples_match_across_languages_and_short_words():
    assert match_score("bug'doy uni", [], "Un 1-nav 50 kg un muka 1 sort 50kg")[0] >= 0.5
    assert match_score("мука", [], "Un oliy nav 50 kg qop")[0] >= 0.5
    assert match_score("sement M400", [], "Цемент М400 50 кг")[0] >= 0.5
    assert match_score("shakar", [], "Un 1-nav 50 kg")[0] == 0.0  # sugar is not flour


class FakeSearch:
    name = "fake"

    def search(self, query, language="en", limit=10):
        from app.integrations.search import SearchHit
        return [
            SearchHit("Golden Mill — un ishlab chiqaruvchi", "https://goldenmill.uz/", "Bug'doy uni optom, zavod narxida. sales@goldenmill.uz", ""),
            SearchHit("Golden Mill — narxlar", "https://goldenmill.uz/narx", "1-nav un 50 kg qop", ""),
            SearchHit("Un — Vikipediya", "https://uz.wikipedia.org/wiki/Un", "Un — donni maydalab olinadigan mahsulot", ""),
            SearchHit("Un narxi oshdi", "https://kun.uz/news/2026/un", "Bozorda un narxi", ""),
            SearchHit("Flour mill plant 30 t/day", "https://millplant.cn/flour-mill.pdf", "flour production line", ""),
        ][:limit]


def test_web_leads_are_saved_shown_and_contacted_only_on_request(monkeypatch):
    import app.integrations.search as search
    from app.integrations.messaging import EmailChannel
    monkeypatch.setattr(search, "get_search_provider", lambda: FakeSearch())
    monkeypatch.setenv("DISCOVERY_FETCH_CONTACTS", "0")
    sent = []
    monkeypatch.setattr(EmailChannel, "send", lambda self, to, subject, body, ref, reply_to=None: sent.append((to, subject, body)) or "<id@test>")
    h = buyer()
    d = _deal(h, FLOUR)
    leads = _events(d, "web_leads")[-1]["leads"]
    domains = {x["website"] for x in leads}
    assert domains == {"https://goldenmill.uz"}  # wikipedia, news and a PDF are not companies
    lead = leads[0]
    assert lead["email"] == "sales@goldenmill.uz" and lead["country"] == "UZ"
    assert any("Internetda" in e["msg"]["text"] for e in _events(d, "message") if e["msg"]["role"] == "agent")
    assert not sent  # found, never written to on the agent's own initiative

    r = client.post(f"/api/deals/{d['id']}/leads/{lead['supplier_id']}/contact", headers=h)
    assert r.status_code == 200, r.text
    assert len(sent) == 1 and sent[0][0] == "sales@goldenmill.uz"
    assert "BTWMarket" in sent[0][2] and "[RFQ-" in sent[0][1] and not sent[0][1].startswith("Re:")  # discloses the agent; the inbox poller can thread replies
    d2 = client.get(f"/api/deals/{d['id']}/events", headers=h).json()
    evs = d2 if isinstance(d2, list) else d2.get("events", [])
    assert any(e["type"] == "lead_contacted" for e in evs)
    # asking twice does not send twice
    assert client.post(f"/api/deals/{d['id']}/leads/{lead['supplier_id']}/contact", headers=h).status_code == 200 and len(sent) == 1
