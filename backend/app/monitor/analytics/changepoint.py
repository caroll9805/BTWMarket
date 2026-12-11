"""Coordinated-pricing signals: several sellers in one market lifting prices at the same time.

Per seller, a one-sided (upward) CUSUM on daily log returns finds a change point:
    S_t = max(0, S_{t-1} + r_t − k),  alarm when S_t > h
with k and h scaled by the seller's own robust return volatility. The onset is the last day S was zero
before the alarm. A market is flagged when ≥ `min_sellers` (and ≥ `min_share` of active sellers) have onsets
within `sync_days` of each other, and their price levels over the window are positively correlated.
This is a screening signal for investigators, not proof of collusion.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class ChangePoint:
    onset: int  # index into the series
    alarm: int
    size: float  # log change from onset to end


def cusum_up(logp: np.ndarray, k_sigma: float = 0.5, h_sigma: float = 5.0, sigma_floor: float = 0.004,
             baseline: int | None = None) -> ChangePoint | None:
    """Upward CUSUM. Returns [0, baseline) are used to estimate the in-control mean and σ; monitoring starts at
    `baseline` (default: the last 21 returns), so slow drift months ago cannot raise an alarm today."""
    x = np.asarray(logp, dtype=float)
    if len(x) < 15:
        return None
    r = np.diff(x)
    b = baseline if baseline is not None else max(10, len(r) - 21)
    b = int(min(max(b, 5), len(r) - 1))
    ref = r[:b]
    med = np.median(ref)
    sigma = 1.4826 * np.median(np.abs(ref - med))
    if sigma < sigma_floor:
        # mostly-flat, tick-rounded prices (MAD ≈ 0): fall back to the standard deviation so a single price tick
        # (e.g. 50 so'm on 4 000) is treated as noise, not as a change
        sigma = max(float(np.std(ref)), sigma_floor)
    k, h = k_sigma * sigma, h_sigma * sigma
    s, onset = 0.0, b
    for t in range(b, len(r)):
        s_new = max(0.0, s + (r[t] - med) - k)
        if s == 0.0 and s_new > 0:
            onset = t  # x[t] is the last in-control level; the rise starts on day t+1
        s = s_new
        if s > h:
            # refine: within (last zero, alarm], the rise begins on the day of the largest single return
            j = onset + int(np.argmax(r[onset:t + 1]))
            return ChangePoint(onset=j + 1, alarm=t + 1, size=float(x[-1] - x[j]))
    return None


@dataclass
class Coordination:
    sellers: list  # seller ids that moved together
    onsets: dict  # seller id → onset date (ISO)
    sizes: dict  # seller id → % change
    median_change_pct: float
    sync_spread_days: int
    mean_corr: float
    active_sellers: int
    window_start: pd.Timestamp
    window_end: pd.Timestamp


def detect_coordinated(prices: pd.DataFrame, window_days: int = 21, sync_days: int = 3, min_sellers: int = 3,
                       min_share: float = 0.5, min_change_pct: float = 5.0, min_corr: float = 0.5) -> Coordination | None:
    """prices: index = day, columns = seller id, values = that seller's price (gaps allowed)."""
    p = prices.sort_index().ffill(limit=5)
    p.index = pd.to_datetime(p.index)
    end = p.index[-1]
    start = end - pd.Timedelta(days=window_days)
    hist = p[p.index > end - pd.Timedelta(days=120)]
    active = [c for c in hist.columns if hist[c].loc[hist.index > start].notna().sum() >= window_days * 0.6]
    if len(active) < min_sellers:
        return None
    cps: dict = {}
    for c in active:
        s = hist[c].dropna()
        if len(s) < 30:
            continue
        lp = np.log(s.to_numpy(dtype=float))
        baseline = int((s.index <= start).sum()) - 1
        cp = cusum_up(lp, baseline=max(10, baseline - 2))
        if cp and s.index[cp.onset] > start - pd.Timedelta(days=2) and (np.exp(cp.size) - 1) * 100 >= min_change_pct:
            cps[c] = (s.index[cp.onset], (np.exp(cp.size) - 1) * 100)
    if len(cps) < min_sellers:
        return None
    # largest group of onsets within sync_days of each other
    items = sorted(cps.items(), key=lambda kv: kv[1][0])
    best: list = []
    for i, (_, (d0, _)) in enumerate(items):
        group = [kv for kv in items[i:] if (kv[1][0] - d0).days <= sync_days]
        if len(group) > len(best):
            best = group
    if len(best) < min_sellers or len(best) / len(active) < min_share:
        return None
    ids = [kv[0] for kv in best]
    # co-movement of price *levels* over the window: sellers stepping up a day apart still correlate strongly,
    # whereas correlating daily returns would miss them
    levels = np.log(p[ids]).loc[p.index > start - pd.Timedelta(days=7)].dropna(how="all")
    corr = levels.corr().to_numpy()
    mean_corr = float(np.nanmean(corr[np.triu_indices(len(ids), k=1)])) if len(ids) > 1 else 0.0
    if mean_corr < min_corr:
        return None
    onsets = [kv[1][0] for kv in best]
    sizes = {str(k): round(float(v[1]), 2) for k, v in best}
    return Coordination(sellers=[str(i) for i in ids], onsets={str(k): v[0].date().isoformat() for k, v in best}, sizes=sizes,
                        median_change_pct=round(float(np.median(list(sizes.values()))), 2),
                        sync_spread_days=int((max(onsets) - min(onsets)).days), mean_corr=round(mean_corr, 3),
                        active_sellers=len(active), window_start=min(onsets), window_end=end)
