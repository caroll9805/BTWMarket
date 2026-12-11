"""Negotiation Agent — deterministic multi-issue strategy. Every move is permission-checked.

What it negotiates: unit price, MOQ, deposit / payment terms, Incoterm (delivered price), lead time,
price tiers and samples. Missing information is always clarified first.

Hard rules (tested):
- Never fabricate a competing offer: a price reference is used only if a REAL competing quotation exists,
  and the competitor's identity is never disclosed.
- Never propose a price above the buyer's ceiling, never reveal the ceiling or the budget.
- Never accept anything: acceptance and selection are human-only. When an offer meets the buyer's
  goals the agent RECOMMENDS it to the buyer instead of replying.
- Concede gradually: counter-offers climb from the buyer's target toward the ceiling over rounds.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from ..domain.permissions import AgentPolicy, check_action

LADDER = [Decimal("0"), Decimal("0.4"), Decimal("0.75")]  # share of (ceiling - target) conceded per round
MAX_ANCHOR_DISCOUNT = Decimal("0.70")  # never open below 70% of the supplier's price — damages trust


@dataclass
class QuoteSnapshot:
    quotation_id: str
    supplier_id: str
    unit_price: Decimal | None
    currency: str
    missing_fields: list[str]
    rounds_done: int
    moq: int | None = None
    deposit_percent: Decimal | None = None
    total_lead_days: int | None = None
    incoterm: str | None = None


@dataclass
class Playbook:
    """Buyer's negotiation goals. Stored in procurement_requests.agent_policy (confidential)."""
    max_rounds: int = 3
    max_deposit_percent: Decimal | None = Decimal("30")
    acceptable_incoterms: list[str] = field(default_factory=list)  # empty = any
    preferred_incoterm: str = "DAP"
    destination: str = "Tashkent, Uzbekistan"
    request_samples: bool = False
    request_price_tiers: bool = True
    reveal_target: bool = True
    days_until_deadline: int | None = None

    @staticmethod
    def from_policy(p: dict, destination: str, days_until_deadline: int | None) -> "Playbook":
        def dec(v):
            return Decimal(str(v)) if v not in (None, "") else None
        return Playbook(
            max_rounds=int(p.get("max_rounds", 3)),
            max_deposit_percent=dec(p.get("max_deposit_percent", 30)),
            acceptable_incoterms=[x.upper() for x in p.get("acceptable_incoterms", [])],
            preferred_incoterm=(p.get("preferred_incoterm") or "DAP").upper(),
            destination=destination,
            request_samples=bool(p.get("request_samples", False)),
            request_price_tiers=bool(p.get("request_price_tiers", True)),
            reveal_target=bool(p.get("reveal_target", True)),
            days_until_deadline=days_until_deadline,
        )


def _q(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def proposed_price(price: Decimal, target: Decimal | None, ceiling: Decimal | None, best_comp: Decimal | None, round_no: int) -> Decimal | None:
    """Concession ladder. Returns None when no evidence-based number can be proposed."""
    cand = None
    if target is not None and ceiling is not None and ceiling >= target:
        cand = target + (ceiling - target) * LADDER[min(round_no, len(LADDER) - 1)]
    elif target is not None:
        cand = target
    if best_comp is not None and best_comp < price and (cand is None or best_comp < cand):
        cand = best_comp
    if cand is None:
        return None
    cand = max(cand, price * MAX_ANCHOR_DISCOUNT)
    if ceiling is not None:
        cand = min(cand, ceiling)
    cand = _q(cand)
    return cand if cand < price else None


# ---------------- message phrases (supplier-facing, non-binding) ----------------
P = {
    "en": {
        "hello": "Dear {name} team,", "thanks": "Thank you for your quotation.",
        "clarify": "To evaluate your offer, could you please confirm: {items}?",
        "counter": "We have a comparable offer for a similar specification. Could you do {price} {cur} per unit for {qty} units?",
        "counter_target": "Our target price for {qty} units is {price} {cur} per unit. Can you meet this price?",
        "discount": "Is there any flexibility on the unit price for {qty} units?",
        "tiers": "Please also share your price tiers (e.g. for {t1} and {t2} units).",
        "deposit": "Could you accept a deposit of no more than {pct}% with the balance before shipment against inspection?",
        "incoterm": "Please quote {term} {dest} so we can compare delivered prices.",
        "lead": "We need delivery within {days} days. Can production be expedited, or is air freight possible?",
        "moq": "Our quantity is {qty} units. Can you accept this quantity, and at what unit price?",
        "samples": "Can you send a pre-production sample? Please state its cost and delivery time.",
        "bafo": "We are finalising our decision. Please send your best and final offer (price, MOQ, payment terms, delivery) within 2 days.",
        "followup": "We are following up on our request {ref}. Could you let us know whether you can quote?",
        "answer": "{text}",
        "close": "This message is not an order or acceptance of any offer.\n\nBest regards,\nBTWMarket procurement team",
    },
    "ru": {
        "hello": "Уважаемая команда {name},", "thanks": "Спасибо за ваше предложение.",
        "clarify": "Чтобы оценить предложение, уточните, пожалуйста: {items}.",
        "counter": "У нас есть сопоставимое предложение на аналогичную спецификацию. Можете ли вы предложить {price} {cur} за единицу при объёме {qty} шт.?",
        "counter_target": "Наша целевая цена при объёме {qty} шт. — {price} {cur} за единицу. Сможете ли вы её обеспечить?",
        "discount": "Есть ли возможность снизить цену за единицу при объёме {qty} шт.?",
        "tiers": "Пришлите также цены для объёмов {t1} и {t2} шт.",
        "deposit": "Готовы ли вы работать с предоплатой не более {pct}%, остаток — перед отгрузкой после инспекции?",
        "incoterm": "Просим дать цену на условиях {term} {dest}, чтобы сравнить цены с доставкой.",
        "lead": "Нам нужна поставка в течение {days} дней. Можно ли ускорить производство или отправить авиа?",
        "moq": "Нам нужно {qty} шт. Можете ли вы принять такой объём и по какой цене?",
        "samples": "Можете ли вы отправить предсерийный образец? Укажите стоимость и срок.",
        "bafo": "Мы принимаем решение. Пришлите, пожалуйста, ваше лучшее окончательное предложение (цена, MOQ, оплата, сроки) в течение 2 дней.",
        "followup": "Напоминаем о нашем запросе {ref}. Сообщите, пожалуйста, сможете ли вы дать предложение.",
        "answer": "{text}",
        "close": "Это сообщение не является заказом или акцептом предложения.\n\nС уважением,\nОтдел закупок BTWMarket",
    },
    "tr": {
        "hello": "Sayın {name} ekibi,", "thanks": "Teklifiniz için teşekkür ederiz.",
        "clarify": "Teklifinizi değerlendirebilmemiz için lütfen şunları teyit eder misiniz: {items}?",
        "counter": "Benzer bir spesifikasyon için karşılaştırılabilir bir teklifimiz var. {qty} adet için birim fiyatı {price} {cur} yapabilir misiniz?",
        "counter_target": "{qty} adet için hedef birim fiyatımız {price} {cur}. Bu fiyatı karşılayabilir misiniz?",
        "discount": "{qty} adet için birim fiyatta esneklik var mı?",
        "tiers": "Lütfen {t1} ve {t2} adet için fiyat kademelerinizi de paylaşın.",
        "deposit": "En fazla %{pct} peşinat, bakiyesi denetim sonrası sevkiyattan önce olacak şekilde kabul eder misiniz?",
        "incoterm": "Teslim fiyatlarını karşılaştırabilmemiz için lütfen {term} {dest} fiyatı verin.",
        "lead": "Teslimatın {days} gün içinde olması gerekiyor. Üretim hızlandırılabilir mi veya hava kargo mümkün mü?",
        "moq": "İhtiyacımız {qty} adet. Bu miktarı kabul edebilir misiniz, birim fiyat ne olur?",
        "samples": "Üretim öncesi numune gönderebilir misiniz? Lütfen maliyetini ve süresini belirtin.",
        "bafo": "Kararımızı vermek üzereyiz. Lütfen 2 gün içinde en iyi ve son teklifinizi (fiyat, MOQ, ödeme, teslim) gönderin.",
        "followup": "{ref} numaralı talebimizi hatırlatırız. Teklif verip veremeyeceğinizi bildirir misiniz?",
        "answer": "{text}",
        "close": "Bu mesaj bir sipariş veya teklif kabulü değildir.\n\nSaygılarımızla,\nBTWMarket satın alma ekibi",
    },
    "zh": {
        "hello": "{name} 团队您好，", "thanks": "感谢您的报价。",
        "clarify": "为便于评估，请确认以下信息：{items}。",
        "counter": "我们收到了同类规格的可比报价。{qty} 件的单价能否做到 {price} {cur}？",
        "counter_target": "{qty} 件的目标单价为 {price} {cur}，请问能否满足？",
        "discount": "{qty} 件的单价是否还有优惠空间？",
        "tiers": "请同时提供 {t1} 件和 {t2} 件的阶梯价格。",
        "deposit": "能否接受不超过 {pct}% 的定金，余款在验货后发货前支付？",
        "incoterm": "请按 {term} {dest} 报价，以便比较到岸价格。",
        "lead": "我们需要在 {days} 天内到货。能否加急生产或安排空运？",
        "moq": "我们的数量为 {qty} 件。能否接受该数量？单价是多少？",
        "samples": "能否提供产前样品？请告知费用和时间。",
        "bafo": "我们即将做出决定。请在 2 天内提供您的最终最优报价（价格、起订量、付款方式、交期）。",
        "followup": "跟进我们的询价 {ref}，请告知能否报价。",
        "answer": "{text}",
        "close": "本邮件不构成订单或对任何报价的接受。\n\n此致\nBTWMarket 采购团队",
    },
    "uz": {
        "hello": "Hurmatli {name} jamoasi,", "thanks": "Taklifingiz uchun rahmat.",
        "clarify": "Taklifni baholash uchun iltimos aniqlashtiring: {items}.",
        "counter": "O‘xshash spetsifikatsiya bo‘yicha boshqa taklifimiz bor. {qty} dona uchun 1 dona narxini {price} {cur} qila olasizmi?",
        "counter_target": "{qty} dona uchun maqsad narximiz — 1 dona {price} {cur}. Shu narxga rozimisiz?",
        "discount": "{qty} dona uchun narxni pasaytirish imkoni bormi?",
        "tiers": "{t1} va {t2} dona uchun narxlarni ham yuboring.",
        "deposit": "Oldindan to‘lov ko‘pi bilan {pct}% bo‘lsa, qolgani tekshiruvdan keyin jo‘natishdan oldin — rozimisiz?",
        "incoterm": "Yetkazilgan narxni solishtirish uchun {term} {dest} shartida narx bering.",
        "lead": "Mahsulot {days} kun ichida kerak. Ishlab chiqarishni tezlashtirish yoki havo yo‘li bilan yuborish mumkinmi?",
        "moq": "Bizga {qty} dona kerak. Shu miqdorni qabul qila olasizmi va narxi qancha bo‘ladi?",
        "samples": "Namuna yubora olasizmi? Narxi va muddatini yozing.",
        "bafo": "Qaror qabul qilyapmiz. Iltimos, eng yaxshi va yakuniy taklifingizni (narx, MOQ, to‘lov, muddat) yuboring.",
        "followup": "{ref} so‘rovimiz bo‘yicha eslatma. Taklif bera olasizmi?",
        "answer": "{text}",
        "close": "Bu xabar buyurtma yoki taklifni qabul qilish emas.\n\nHurmat bilan,\nBTWMarket xarid agenti",
    },
}

# Tactic phrases used by the agent-first negotiation strategy (app/agent/strategy.py)
P_TACTICS = {
    "en": {
        "anchor": "We are comparing several offers for {qty} units. To move forward with you, we would need {price} {cur} per unit. Is that possible?",
        "volume": "This is the whole order of {qty} units with one supplier. With that volume, could you meet {price} {cur} per unit?",
        "prepay": "We can pay {pct}% up front, which speeds up your cash flow. In return, could you do {price} {cur} per unit?",
        "fastpay": "We can pay the balance within 3 days of delivery. In return, could you do {price} {cur} per unit?",
    },
    "ru": {
        "anchor": "Мы сравниваем несколько предложений на {qty} шт. Чтобы двигаться дальше с вами, нам нужна цена {price} {cur} за единицу. Возможно ли это?",
        "volume": "Это весь заказ на {qty} шт. у одного поставщика. При таком объёме сможете ли вы дать {price} {cur} за единицу?",
        "prepay": "Мы можем внести {pct}% предоплаты — это ускорит ваш оборот. Взамен сможете ли вы дать {price} {cur} за единицу?",
        "fastpay": "Мы можем оплатить остаток в течение 3 дней после доставки. Взамен сможете ли вы дать {price} {cur} за единицу?",
    },
    "tr": {
        "anchor": "{qty} adet için birkaç teklifi karşılaştırıyoruz. Sizinle ilerlemek için birim fiyatın {price} {cur} olması gerekiyor. Mümkün mü?",
        "volume": "Bu, {qty} adetlik siparişin tamamı ve tek tedarikçiyle. Bu hacimde birim fiyatı {price} {cur} yapabilir misiniz?",
        "prepay": "%{pct} peşin ödeme yapabiliriz; bu nakit akışınızı hızlandırır. Karşılığında birim fiyatı {price} {cur} yapabilir misiniz?",
        "fastpay": "Kalan tutarı teslimattan sonra 3 gün içinde ödeyebiliriz. Karşılığında birim fiyatı {price} {cur} yapabilir misiniz?",
    },
    "zh": {
        "anchor": "我们正在比较 {qty} 件的多家报价。若要与贵司继续合作，单价需为 {price} {cur}。可以吗？",
        "volume": "这是 {qty} 件的整单，只交给一家供应商。按此数量，单价能否做到 {price} {cur}？",
        "prepay": "我们可以预付 {pct}%，加快贵司回款。作为交换，单价能否做到 {price} {cur}？",
        "fastpay": "我们可在到货后 3 天内付清余款。作为交换，单价能否做到 {price} {cur}？",
    },
    "uz": {
        "anchor": "{qty} dona uchun bir nechta taklifni solishtiryapmiz. Siz bilan davom etish uchun 1 dona narxi {price} {cur} bo‘lishi kerak. Iloji bormi?",
        "volume": "Bu buyurtmaning hammasi — {qty} dona, bitta yetkazib beruvchida. Shu hajmda 1 dona narxini {price} {cur} qila olasizmi?",
        "prepay": "{pct}% oldindan to‘lay olamiz — bu aylanmangizni tezlashtiradi. Evaziga 1 dona narxini {price} {cur} qila olasizmi?",
        "fastpay": "Qolgan summani yetkazilgandan keyin 3 kun ichida to‘laymiz. Evaziga 1 dona narxini {price} {cur} qila olasizmi?",
    },
}
for _l, _d in P_TACTICS.items():
    P[_l].update(_d)


FIELD_NAMES = {
    "uz": {"unit_price": "1 dona narxi", "currency": "valyuta", "moq": "eng kam buyurtma", "production_lead_time_days": "ishlab chiqarish muddati",
           "incoterm": "yetkazish sharti", "payment_terms": "to‘lov sharti", "shipping_time_days": "yetkazish muddati", "validity_days": "taklif amal qilish muddati"},
    "en": {"unit_price": "unit price", "currency": "currency", "moq": "minimum order quantity", "production_lead_time_days": "production lead time",
           "incoterm": "delivery terms (Incoterm)", "payment_terms": "payment terms", "shipping_time_days": "shipping time", "validity_days": "quotation validity"},
    "ru": {"unit_price": "цена за единицу", "currency": "валюта", "moq": "минимальный заказ", "production_lead_time_days": "срок производства",
           "incoterm": "условия поставки (Инкотермс)", "payment_terms": "условия оплаты", "shipping_time_days": "срок доставки", "validity_days": "срок действия предложения"},
    "tr": {"unit_price": "birim fiyat", "currency": "para birimi", "moq": "minimum sipariş miktarı", "production_lead_time_days": "üretim süresi",
           "incoterm": "teslim şekli (Incoterm)", "payment_terms": "ödeme koşulları", "shipping_time_days": "nakliye süresi", "validity_days": "teklif geçerliliği"},
    "zh": {"unit_price": "单价", "currency": "币种", "moq": "起订量", "production_lead_time_days": "生产交期", "incoterm": "贸易条款",
           "payment_terms": "付款方式", "shipping_time_days": "运输时间", "validity_days": "报价有效期"},
}


def compose(language: str, supplier_name: str, parts: list[tuple[str, dict]], greet_thanks: bool = True) -> str:
    lang = language if language in P else "en"
    ph = P[lang]
    lines = [ph["hello"].format(name=supplier_name), ""]
    if greet_thanks:
        lines.append(ph["thanks"])
    bullets = [ph[code].format(**params) for code, params in parts]
    if len(bullets) == 1:
        lines.append(bullets[0])
    else:
        lines += [f"{i}. {b}" for i, b in enumerate(bullets, 1)]
    lines += ["", ph["close"]]
    return "\n".join(lines)


def plan_next_move(target: QuoteSnapshot, competitors: list[QuoteSnapshot], policy: AgentPolicy, quantity: int,
                   messages_sent: int = 0, playbook: Playbook | None = None, language: str = "en",
                   supplier_name: str = "Supplier", bafo_requested: bool = False) -> dict:
    pb = playbook or Playbook()
    lang = language if language in P else "en"

    def result(action, perm_action, parts, reason, perm_ctx=None, **extra):
        d = check_action(policy, perm_action, {"messages_sent": messages_sent, **(perm_ctx or {})})
        return {"action": action, "allowed": d.allowed, "reason": reason if d.allowed else d.reason,
                "needs_approval": d.needs_human_approval, "message": compose(lang, supplier_name, parts),
                "asks": [p[0] for p in parts], **extra}

    def recommend(reason):
        return {"action": "recommend_to_buyer", "allowed": True, "reason": reason, "needs_approval": False, "message": None, "asks": []}

    # 1. Missing information first
    if target.missing_fields or target.unit_price is None:
        items = ", ".join(FIELD_NAMES[lang].get(f, f.replace("_", " ")) for f in (target.missing_fields or ["unit_price"]))
        return result("send_clarification", "send_clarification", [("clarify", {"items": items})], "Quotation is incomplete")

    price, cur = target.unit_price, target.currency
    same_cur = [c for c in competitors if c.currency == cur and c.supplier_id != target.supplier_id and c.unit_price is not None]
    best_comp = min((c.unit_price for c in same_cur), default=None)

    # 2. Rounds exhausted → best-and-final once, then hand over to the buyer
    if target.rounds_done >= pb.max_rounds:
        if not bafo_requested:
            return result("request_bafo", "request_discount", [("bafo", {})], "Rounds exhausted — asking for best and final offer")
        return recommend("Negotiation finished — buyer decides")

    parts: list[tuple[str, dict]] = []
    perm_action, proposed, used_comp = "request_discount", None, False

    # 3. Price
    price_ok = policy.target_unit_price is not None and price <= policy.target_unit_price
    if not price_ok:
        proposed = proposed_price(price, policy.target_unit_price, policy.max_unit_price, best_comp, target.rounds_done)
        if policy.mode >= 4 and policy.max_unit_price is not None and proposed is not None:
            perm_action = "counter_offer"
            used_comp = best_comp is not None and proposed >= best_comp
            parts.append(("counter" if used_comp else "counter_target", {"price": proposed, "cur": cur, "qty": quantity}))
        elif policy.target_unit_price is not None and pb.reveal_target and policy.target_unit_price < price:
            proposed = _q(policy.target_unit_price)
            parts.append(("counter_target", {"price": proposed, "cur": cur, "qty": quantity}))
        else:
            proposed = None
            parts.append(("discount", {"qty": quantity}))

    # 4. Terms
    if target.moq is not None and target.moq > quantity:
        parts.append(("moq", {"qty": quantity}))
    if pb.max_deposit_percent is not None and target.deposit_percent is not None and target.deposit_percent > pb.max_deposit_percent:
        parts.append(("deposit", {"pct": format(pb.max_deposit_percent.normalize(), "f")}))
    if pb.acceptable_incoterms and target.incoterm and target.incoterm not in pb.acceptable_incoterms:
        parts.append(("incoterm", {"term": pb.preferred_incoterm, "dest": pb.destination}))
    if pb.days_until_deadline is not None and target.total_lead_days is not None and target.total_lead_days > pb.days_until_deadline:
        parts.append(("lead", {"days": pb.days_until_deadline}))
    if target.rounds_done == 0:
        if pb.request_price_tiers and not price_ok:
            parts.append(("tiers", {"t1": int(quantity * 1.5), "t2": quantity * 2}))
        if pb.request_samples:
            parts.append(("samples", {}))

    # 5. Nothing left to improve → recommend to the buyer (never accept)
    if not parts:
        return recommend("Offer meets the buyer's goals — buyer decides")

    ctx = {"proposed_unit_price": proposed, "currency": cur} if perm_action == "counter_offer" else {}
    return result(perm_action, perm_action, parts,
                  "Real lower comparable quotation exists" if used_comp else "Improving terms toward the buyer's goals",
                  perm_ctx=ctx, proposed_unit_price=str(proposed) if proposed is not None else None)


def followup_message(language: str, supplier_name: str, ref: str) -> str:
    return compose(language, supplier_name, [("followup", {"ref": ref})], greet_thanks=False)


def answer_message(language: str, supplier_name: str, answers: list[str]) -> str:
    return compose(language, supplier_name, [("answer", {"text": a}) for a in answers], greet_thanks=False)
