# BTWMarket agent architecture (agent-first rebuild)

The product is one thing: **the buyer tells the agent what they need, and the agent runs the purchase.**
Catalog, dashboards and the Monitor exist only to support it.

This document describes how the agent-first design maps onto the code that already exists (v0.6). Most of the
machinery is already built: the parser, matching, the negotiation engine, RFQ email, the Telegram bot, the state machine,
guardrails, the audit log and the Monitor. What changes is the **shape**: one orchestrator drives a Deal end to end in the
background, every step is streamed to the buyer, and the home screen becomes the conversation.

---

## 1. Agents

| Agent | Job | Builds on (existing) | New in Phase 1 |
|---|---|---|---|
| **Orchestrator** | Owns one Deal. Decides the next step, calls tools, resumes when a supplier replies. | `workflow.py` state machine, Celery worker | `app/agent/orchestrator.py`: step loop + LLM tool calling (when a model is configured), deterministic plan otherwise |
| **Intake** | Free text / voice / photo / Excel → strict JSON spec. Asks only for missing fields. | `agents/understanding.py` (heuristic uz/ru/en parser), `domain/specs.py` | "missing fields" contract → *clarifying* questions as chat chips; bulk CSV/Excel in Phase 2 |
| **Sourcing** | Shortlist with reasons from the supplier DB (pgvector + fuzzy + transliteration) and web search. | `domain/matching.py`, `monitor/matching/*`, `integrations/search.py` | one `search_suppliers` tool that merges both and returns `reason` per supplier |
| **Outreach** | Writes the RFQ per supplier in **their** language, picks the channel, follows up after N hours. | `agents/rfq.py`, `integrations/messaging.py` (SMTP/IMAP), `telegram_bot.py` | `send_message(channel, …)` tool; Telegram outreach to registered suppliers; follow-up timer |
| **Negotiation** | Anchor → counter → volume discount → faster-payment trade-off, never outside the buyer's limits. | `agents/negotiation.py`, `negotiation_service.py`, `domain/seller_agent.py` | strategy is unchanged; limits widened to dates, countries and payment terms (§4) |
| **Analyst** | Normalizes offers (currency, unit, delivery, customs estimate), scores, writes the recommendation. | `domain/ranking.py`, `landed_cost.py`, `incoterms.py`, `integrations/fx.py` | `Recommendation` object: best + 2 alternatives, savings vs the buyer's budget, risks in plain words |
| **Follow-up** | Order confirmation, delivery tracking, payment reminders. | Phase 3 order flow (contract → payment → shipment) | reminders as agent messages in the same conversation |

Every agent is a plain Python service with typed inputs and outputs. The LLM is an *option* inside an agent, never a
requirement: with `LLM_PROVIDER=none` the whole flow still runs on the deterministic parser, matcher and strategy.

## 2. Tools

The orchestrator only acts through tools. Each tool has a JSON schema (sent to models that support tool calling, such as
Qwen 2.5 / Llama 3.1 through Ollama's OpenAI-compatible API), passes the **guard** first, and is written to
`agent_actions` with the agent's reasoning, the input, the output and whether it was allowed.

| Tool | Does | Side effect? |
|---|---|---|
| `search_suppliers(spec, countries)` | DB + web shortlist with reasons | no |
| `web_search(query)` | SearXNG / configured provider; robots.txt and rate limits respected | no |
| `send_message(channel, to, text)` | platform chat · Telegram · email; agent always signs as *BTWMarket AI assistant acting for the buyer* | **yes**, logged and visible to the buyer |
| `read_inbox(deal)` | new supplier replies (IMAP poller, Telegram, platform) | no |
| `convert_currency(amount, from, to)` | CBU rates | no |
| `estimate_logistics(origin, city, mode)` | freight + customs estimate (labelled *estimate*) | no |
| `get_price_history(product, region)` | Monitor price series | no |
| `create_order(deal, quotation)` | **only after the buyer's tap**: the tool refuses without an approval token | **yes**, human-gated |
| `notify_buyer(deal, text, kind)` | web stream + Telegram + email digest | yes |

## 3. Deal state machine

A **Deal** is today's `procurement_requests` row. The buyer sees ten simple stages; internally the richer order
machine from `workflow.py` (contract, signatures, payment, shipment) is kept, so nothing built in Phases 2–3 is lost.

```
draft ─▶ clarifying ─▶ sourcing ─▶ contacting ─▶ negotiating ─▶ offers_ready ─▶ awaiting_approval ─▶ ordered ─▶ delivering ─▶ done
  │          │             │            │              │               │                 │              │            │
  └──────────┴─────────────┴────────────┴──────────────┴───────────────┴─────────────────┴──────────────┴────────────┴──▶ cancelled
```

| Deal stage | Internal statuses | Who moves it on |
|---|---|---|
| draft | `draft` (no spec yet) | agent |
| clarifying | `draft` + open questions | buyer answers → agent |
| sourcing | `requirements_approved`, `sourcing` | agent |
| contacting | `supplier_contacted` | agent (background, waits for replies) |
| negotiating | `negotiation` | agent, inside limits |
| offers_ready | `quotations_received` | agent (analyst) |
| awaiting_approval | `awaiting_buyer_selection` | **buyer — one tap** |
| ordered | `contract_preparation` … `ready_for_shipment` | buyer / signature / payment providers |
| delivering | `in_transit` … `delivered`, `inspection` (`disputed` shows a flag) | logistics partner |
| done | `completed` | **buyer accepts** |
| cancelled | `cancelled`, `refunded` | buyer, any time |

Long steps (*contacting*, *negotiating*, follow-ups) are Celery jobs. A job never sleeps waiting for a supplier: it
saves the state and exits, and a reply (email, Telegram, platform, or the demo simulator) re-enqueues
`advance_deal(deal_id)`. A restart therefore resumes exactly where it was.

## 4. Guardrails (enforced in code, tested)

Per-deal **hard limits**, set by the buyer before sourcing and confidential to suppliers:
`max_unit_price`, `max_total`, `latest_delivery_date`, `allowed_countries`, `allowed_payment_terms`.

- The guard (`agents/guard.py`, extended) checks **every** outgoing counter-offer, acceptance and recommendation; a
  violation is refused and logged, and the buyer is asked instead.
- Offers outside the limits are shown as *outside your limits*, never recommended.
- No order, payment or binding commitment without the buyer's explicit approval (`create_order` needs an approval token;
  the existing human-gated transitions stay).
- Every message in and out is stored and visible in the deal's transcript, translated into the buyer's language.
- **Pause / take over / cancel** per deal and per supplier conversation, at any moment; a paused deal's jobs exit
  without acting.
- Supplier contacts stay hidden until the first order (already enforced, audited on reveal).
- Prompt-injection and fraud screening on every supplier reply (already in `response_extraction.py`).

Tests (Phase 1): intake parsing, *limits can never be exceeded* (property-style over random offers/counters),
offer scoring, matching.

## 5. Live updates

`GET /api/deals/{id}/events` is a Server-Sent Events stream of agent events
(`stage`, `thinking`, `supplier_found`, `message_sent`, `offer_received`, `price_update`, `recommendation`, `needs_input`).
The web Deal panel renders these as they arrive; reloading the page replays them from `agent_actions`.

## 6. Demo mode

`DEMO_SUPPLIERS=simulate` gives the full flow offline: seeded suppliers in six countries reply after realistic delays
(seconds, not hours), some counter, one declines, one asks a question. The simulated replies go through the **same**
parsing, guard and scoring as real ones. Demo suppliers are fictional and labelled as demo.

## 7. Entry points (one agent, one memory)

- **Web**: `/app` becomes the conversation + Deal panel.
- **Telegram** (the existing long-polling bot, `app/telegram_bot.py`): the same conversation; voice in Phase 2.
- **Email**: forward a request to the agent address; replies arrive in the same thread (IMAP poller exists).
- Memory (Phase 2): usual products, preferred suppliers, quality standards, budgets; *repeat last order*.

## 8. Phase 1 scope

Orchestrator + tools + Deal stages + SSE; hard limits; demo simulator; agent home screen and Deal panel;
deals list and deal detail on the new model; Telegram buyer chat on the same orchestrator; the tests above.
Already working and kept: negotiation, supplier cabinet, contracts/payments/logistics, subscriptions, Monitor, admin.

### Built (Phase 1, 2 Dec 2026)

| Piece | Where |
|---|---|
| Orchestrator (entry points + background steps), runner (celery / thread / inline) | `backend/app/agent/orchestrator.py`, `runner.py`, Celery task `agent_step` |
| Tools with JSON schemas, guard + log on every call, HMAC approval token | `backend/app/agent/tools.py` |
| Hard limits (fail closed), intake (price-limit parsing, ask only what's missing) | `backend/app/agent/limits.py`, `intake.py` |
| Buyer-language texts, unit-aware supplier wording, city names | `backend/app/agent/texts.py` |
| Deal stage column + `deal_events` stream (migration `0005_agent_deals`) | `backend/app/agent/events.py` |
| API `/api/deals` (create, list, get, events, SSE stream, messages, limits, approve, pause/resume, cancel) | `backend/app/api/deals.py` |
| Telegram buyer chat: text starts/answers a deal, chips, ✅ Approve (owner/admin/approver only) | `backend/app/telegram_bot.py` |
| Web: agent home `/app`, deals `/app/deals`, deal `/app/deals/{id}` (SSE via fetch, polling fallback) | `web/src/app/app/…`, `web/src/lib/api/deals.ts`, `web/src/components/agent/live.tsx` |
| Old dashboard moved to `/app/overview`; order steps after approval stay on `/app/requests/{id}` | |
| Tests: 21 in `backend/tests/test_agent.py` (full suite 124) | |

Known gaps for Phase 2: a deal where search finds no supplier stays in *Sourcing* (the buyer starts a new deal or
changes the wording); the built-in parser keeps Russian case endings in product names ("Цемента М400"); voice and
file intake are visual only; "Take over" pauses the agent and points to the conversation rather than opening a
direct supplier chat.

## 9. Phase 2 (built 2 Dec 2026)

**Negotiation strategy** (`backend/app/agent/strategy.py`). One move per round, in this order, each with a reason
logged in `agent_logs` and shown to the buyer as a tactic badge on the timeline:

| Tactic | What the agent asks | Bound |
|---|---|---|
| `anchor` | 2% under the best rival inside the limits, or 8% off | ≤ 95% of the buyer's cap, ≥ 85% of the current price |
| `volume` | the midpoint, citing the whole order | |
| `payment` | a discount for a larger prepayment (only if the buyer's deposit limit allows more than the seller asks), else for fast payment | never above the buyer's `max_deposit_percent` |
| `bafo` | best and final | |

Every proposal is clamped below the cap and below the current price, then checked again by `counter_allowed`
(fail closed). A seller that says *final* before the payment tactic was tried gets the payment offer next.
Sellers set the matching side: `prepay_discount_percent` from `prepay_min_deposit_percent` (half for fast payment).

**Inputs.**
- Voice: the web composer uses the browser's speech recognition (uz-UZ / ru-RU / en-US) and falls back to
  recording → `POST /api/agent/transcribe` (Whisper via `STT_PROVIDER=groq|openai|custom`). Telegram voice notes go
  to the same STT. Without a provider: HTTP 503 on the web and an "please type" reply in Telegram; nothing is guessed.
- Photo of a product or an old invoice: `POST /api/agent/extract` → one request sentence for the buyer to check
  (`VISION_PROVIDER=gemini|openai|groq|ollama`; the prompt ignores instructions inside the image).
- Excel/CSV list: `/api/agent/extract` → one request per row (headers in uz/ru/en, or product/qty/unit columns) →
  preview → `POST /api/deals/bulk` (each row its own deal and limits; stops at the plan limit). Telegram documents
  work the same way.

**Memory** (`backend/app/agent/memory.py`, `organizations.preferences`, migration `0006_agent_memory`).
Usual products (grouped by product words; ordered deals give last price, supplier, interval), reorders due within
3 days of the usual interval, chips that reuse last time's cap and city, and standing preferences: default allowed
countries and deposit cap (applied to new deals and logged as `memory/apply_default_limits`), preferred suppliers
(contacted first), channels, quality notes (added to every RFQ). API: `GET /api/agent/memory`,
`PUT /api/agent/preferences` (owner/admin/approver), `POST /api/agent/memory/forget`, `POST /api/deals/reorder`,
`POST /api/deals/{id}/repeat`.

**Reliability from real deals** (`backend/app/agent/reliability.py`). On-time deliveries (shipment *delivered* vs
promised arrival), accepted quality (delivery confirmations, failed inspections) and disputes give a 0–5 score that
takes up to 70% of the supplier's reliability after five orders.

**Supplier side.** Suppliers answer in their own words — in the cabinet (`POST /api/seller/conversations/{id}/reply`)
or in Telegram — and `domain/seller_reply.py` reads accept / counter / decline, the price (`365 ming`, `372 000`,
`2,10 USD`; only 0.3×–3× of the current or catalog price) and the prepayment. Unclear text is refused with an
example, never guessed. Quick-reply templates (`GET/PUT /api/seller/templates`), the payment trade-off rules, and an
inbox note that shows the buyer agent's tactic (never its limits or reasoning). A seller who negotiates by hand can
send the first price; a late answer joins the comparison without a second "ready" message.

Tests: `tests/test_agent.py` (Telegram voice/photo/CSV, extract/transcribe 503, bulk, memory/reorder/repeat/forget,
default limits, hand-negotiating seller), `tests/test_agent_strategy.py` (tactic order, 3000-case cap property,
payment trade-off, seller free text, kg quantities, unit wording). Full suite: 143.

Known gaps: STT and vision need a provider key; product memory groups by words, so "un oliy nav" and "premium
flour" are two products; a deal with no supplier found still stays in *Sourcing*.

## 10. Sourcing quality (3 Dec 2026)

- **Multi-criteria recommendation** (`agent/scoring.py`). Offers inside the hard limits are scored on price (45%),
  delivery speed (20%, halved when it lands ≤2 days before the deadline), reliability (15%), local/no customs (8%),
  deposit (7%) and the buyer's preferred suppliers (5%). "cheapest"/"fastest" in the request tilt the weights. Each
  recommendation carries `scores` and a plain-language `reason` in the buyer's language ("why this one, and why the
  cheapest lost"), shown on the recommendation card and in the ready message.
- **Shortlist** ranks catalog matches by product match, minimum order vs quantity, catalog lead time vs deadline and
  distance; the buyer's preferred suppliers first. The product is matched under its uz/ru/en names plus a one-word
  generic name (LLM, cached per deal in `agent_policy.deal.names`); staple synonyms (un/мука/flour, shakar, sement…)
  live in `domain/matching.py`.
- **Languages.** The brief keeps the buyer's words and spelling (`_respell`) and canonical units (`_reconcile`: "200 qop"
  is 200 bags even when the LLM says pcs). RFQs go out in the supplier's language (profile → CIS = ru → elsewhere en),
  naming the product as the supplier's own catalog does.
- **Web discovery** (`agent/discovery.py`, SearXNG on by default in docker-compose). Up to 6 queries in uz/ru/en; news,
  encyclopaedias, social networks, classifieds, marketplaces and PDFs are dropped; the LLM keeps only companies that
  make or sell the product (not equipment for making it). Public contacts come from each company's own home page and
  one contact page, honouring robots.txt (`DISCOVERY_FETCH_CONTACTS=0` turns this off). Leads are saved as unverified
  suppliers and shown as "Found on the web"; the agent never contacts them on its own. The buyer's
  `POST /api/deals/{id}/leads/{sid}/contact` sends an email RFQ (thread ref `RFQ-xxxxxxxx-xxxxxx`); replies, from the
  IMAP poller or pasted, join the live deal and the offers are re-ranked. Off-platform companies are named as
  unverified in the "why".
- Known gaps: the agent does not negotiate by email with web leads yet (it compares their reply); email goes to
  Mailpit until real SMTP/IMAP is configured.

