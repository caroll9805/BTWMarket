"""Laspeyres-type price index for the essential-goods basket.

    I_t = Σ_i p_{i,t} · q_{i,0}  /  Σ_i p_{i,0} · q_{i,0}  × 100

q_{i,0} are fixed base quantities (catalog.basket_qty). Gaps up to `ffill_limit` days are carried forward.
Products with no price on the base day are left out of both numerator and denominator, so a region with
a thinner basket still gets a correct index for what it has.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class IndexResult:
    series: pd.Series  # basket index by day (base = 100)
    relatives: pd.DataFrame  # per-product p_t / p_0 × 100
    weights: pd.Series  # expenditure shares at base (sum = 1)
    base_day: pd.Timestamp


def laspeyres(prices: pd.DataFrame, qty: dict[str, float], base_day=None, ffill_limit: int = 14) -> IndexResult:
    """prices: index = day (datetime-like), columns = product slug, values = price (e.g. daily median)."""
    if prices.empty:
        raise ValueError("no prices")
    p = prices.sort_index().ffill(limit=ffill_limit)
    p.index = pd.to_datetime(p.index)
    if base_day is None:
        complete = p.dropna(how="any")
        base_day = complete.index[0] if not complete.empty else p.index[0]
    base_day = pd.Timestamp(base_day)
    if base_day not in p.index:
        raise ValueError(f"base day {base_day.date()} not in data")
    base = p.loc[base_day]
    cols = [c for c in p.columns if c in qty and pd.notna(base[c]) and base[c] > 0]
    if not cols:
        raise ValueError("no product has a base price")
    q = pd.Series({c: qty[c] for c in cols})
    base_cost = float((base[cols] * q).sum())
    # where a product is missing later, hold its base-period cost share flat (neutral) rather than drop it
    filled = p[cols].fillna(base[cols])
    series = (filled * q).sum(axis=1) / base_cost * 100
    rel = p[cols].div(base[cols]) * 100
    weights = (base[cols] * q) / base_cost
    return IndexResult(series.round(4), rel.round(3), weights.round(5), base_day)


def change(series: pd.Series, days: int) -> float | None:
    """Percent change from `days` before the last point to the last point."""
    s = series.dropna()
    if len(s) <= days:
        return None
    last = s.index[-1]
    prev = s[s.index <= last - pd.Timedelta(days=days)]
    if prev.empty or prev.iloc[-1] == 0:
        return None
    return float((s.iloc[-1] / prev.iloc[-1] - 1) * 100)
