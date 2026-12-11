"""Fake-discount detector.

A listing advertises a discount (a strike-through "was" price above the current price). It is flagged when
the advertised saving is not real compared with the price the seller actually charged before:
  * the price was raised within the `lookback_days` before the discount appeared, and/or
  * the "was" price is well above the seller's own reference price (median of the 30 days before that), and
  * the "discounted" price is not meaningfully below that reference.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class FakeDiscount:
    discount_start: pd.Timestamp
    claimed_pct: float  # 1 − price / was_price
    real_pct: float  # 1 − price / reference (negative = actually more expensive)
    reference_price: float
    was_price: float
    price: float
    raised_pct: float  # peak before the discount vs reference
    raised_on: pd.Timestamp | None


def detect_fake_discount(obs: pd.DataFrame, lookback_days: int = 14, min_claimed: float = 5.0, max_real: float = 3.0,
                         min_inflation: float = 8.0) -> FakeDiscount | None:
    """obs: columns day, price, old_price (NaN when no discount shown) for one listing."""
    df = obs.sort_values("day").copy()
    df["day"] = pd.to_datetime(df["day"])
    disc = df[df["old_price"].notna() & (df["old_price"] > df["price"])]
    if disc.empty:
        return None
    # the current discount campaign = the last unbroken run of discounted days
    last = disc["day"].iloc[-1]
    if (df["day"].iloc[-1] - last).days > 2:
        return None  # no discount active now
    run_start = last
    for d in reversed(disc["day"].tolist()):
        if (run_start - d).days <= 2:
            run_start = d
        else:
            break
    cur = df[df["day"] == last].iloc[0]
    pre = df[(df["day"] < run_start - pd.Timedelta(days=lookback_days)) & (df["day"] >= run_start - pd.Timedelta(days=lookback_days + 30))]
    if len(pre) < 7:
        return None
    reference = float(pre["price"].median())
    lead = df[(df["day"] >= run_start - pd.Timedelta(days=lookback_days)) & (df["day"] < run_start)]
    peak = float(lead["price"].max()) if not lead.empty else reference
    raised_on = None
    if not lead.empty and peak > reference:
        raised_on = lead.loc[lead["price"] > reference * 1.03, "day"].min()
    claimed = (1 - float(cur["price"]) / float(cur["old_price"])) * 100
    real = (1 - float(cur["price"]) / reference) * 100
    raised = (peak / reference - 1) * 100
    inflated_was = (float(cur["old_price"]) / reference - 1) * 100
    if claimed >= min_claimed and real <= max_real and (raised >= min_inflation or inflated_was >= min_inflation):
        return FakeDiscount(run_start, round(claimed, 2), round(real, 2), round(reference, 2), float(cur["old_price"]),
                            float(cur["price"]), round(raised, 2), raised_on if pd.notna(raised_on) else None)
    return None


def regional_gaps(latest: dict[str, float], threshold_pct: float = 15.0) -> dict[str, float]:
    """latest: region → recent median price. Returns regions whose price differs from the national median by ≥ threshold."""
    vals = sorted(v for v in latest.values() if v and v > 0)
    if len(vals) < 5:
        return {}
    mid = vals[len(vals) // 2] if len(vals) % 2 else (vals[len(vals) // 2 - 1] + vals[len(vals) // 2]) / 2
    return {r: round((v / mid - 1) * 100, 2) for r, v in latest.items() if v and abs(v / mid - 1) * 100 >= threshold_pct}
