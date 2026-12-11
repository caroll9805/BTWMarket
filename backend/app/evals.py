"""Evaluate the AI agents against the labelled sets in backend/evals/.

    python -m app.evals            # heuristic baseline (no LLM)
    python -m app.evals --llm      # the configured LLM provider (LLM_PROVIDER / LLM_API_KEY)

Reports field-level accuracy for quotation extraction, reply classification and request understanding.
Use it before/after changing prompts or models; add every real mistake you find to the JSONL files.
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from .agents.llm import NoLLM, get_provider
from .agents.replies import classify
from .agents.response_extraction import extract_quotation
from .agents.understanding import understand

EVALS = Path(__file__).resolve().parent.parent / "evals"


def _load(name):
    return [json.loads(line) for line in (EVALS / name).read_text(encoding="utf-8").splitlines() if line.strip()]


def run(use_llm: bool = False, today: date | None = None) -> dict:
    llm = get_provider() if use_llm else NoLLM()
    today = today or date.today()
    f_ok = f_total = k_ok = k_total = 0
    misses = []
    for case in _load("supplier_replies.jsonl"):
        r = extract_quotation(case["text"], llm)
        for key, exp in case["expected_fields"].items():
            got = r["fields"].get(key)
            ok = (got is None) if exp is None else (got is not None and (Decimal(exp) == got if isinstance(got, Decimal) else str(got).upper() == str(exp).upper()))
            f_total += 1
            f_ok += ok
            if not ok:
                misses.append(f"extract {key}: expected {exp}, got {got} | {case['text'][:60]}")
        kinds = set(classify(case["text"], r["fields"].get("unit_price") is not None))
        exp_k = set(case["expected_kinds"])
        k_total += 1
        if exp_k <= kinds:
            k_ok += 1
        else:
            misses.append(f"classify: expected {sorted(exp_k)}, got {sorted(kinds)} | {case['text'][:60]}")
    u_ok = u_total = 0
    for case in _load("buyer_requests.jsonl"):
        out = understand(case["text"], llm, today)
        b, exp = out["brief"], case["expected"]
        checks = {"quantity": b.quantity == exp["quantity"], "language": b.language == exp["language"]}
        if "destination_city" in exp:
            checks["destination_city"] = b.destination_city == exp["destination_city"]
        if "days" in exp:
            checks["deadline"] = b.required_arrival == (today + timedelta(days=exp["days"])).isoformat()
        if "min_attributes" in exp:
            checks["attributes"] = len(b.attributes) >= exp["min_attributes"]
        if exp.get("asks_city"):
            checks["asks_city"] = bool(out["questions"])
        for k, ok in checks.items():
            u_total += 1
            u_ok += ok
            if not ok:
                misses.append(f"understand {k}: {case['text'][:60]}")
    return {
        "mode": "llm" if use_llm else "heuristic",
        "extraction_field_accuracy": round(f_ok / f_total, 3),
        "classification_accuracy": round(k_ok / k_total, 3),
        "understanding_accuracy": round(u_ok / u_total, 3),
        "misses": misses,
    }


if __name__ == "__main__":
    res = run("--llm" in sys.argv)
    print(json.dumps(res, ensure_ascii=False, indent=2))
