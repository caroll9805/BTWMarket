"""Price anomaly detection.

1. Spikes in a market (product × region): the recent change is compared with the market's own history
   using a robust z-score (median / MAD, so past spikes don't hide new ones) and with an expected level from
   a seasonal baseline (Prophet when installed, otherwise a robust Theil–Sen trend on log prices).
2. Seller outliers: Isolation Forest over seller-day features (price vs market median, 1- and 7-day returns,
   deviation from the seller's own norm) to find a single shop pricing far from everyone else.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

MAD_SCALE = 0.6745


def robust_z(x: float | np.ndarray, reference: np.ndarray) -> float | np.ndarray:
    """0.6745·(x − median) / MAD. Falls back to the mean absolute deviation when MAD = 0 (flat history)."""
    ref = np.asarray(reference, dtype=float)
    ref = ref[~np.isnan(ref)]
    if ref.size < 5:
        return np.zeros_like(np.asarray(x, dtype=float)) if np.ndim(x) else 0.0
    med = np.median(ref)
    mad = np.median(np.abs(ref - med))
    if mad == 0:
        mad = np.mean(np.abs(ref - med)) / 0.7979 or 1e-9  # mean-abs-dev → σ-consistent scale
    return MAD_SCALE * (np.asarray(x, dtype=float) - med) / mad


# ---------------- seasonal / trend baseline ----------------
def _theil_sen(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    idx = np.arange(len(x))
    i, j = np.triu_indices(len(idx), k=1)
    if len(i) > 4000:  # subsample pairs for speed, deterministic
        sel = np.linspace(0, len(i) - 1, 4000).astype(int)
        i, j = i[sel], j[sel]
    slopes = (y[j] - y[i]) / (x[j] - x[i])
    slope = float(np.median(slopes))
    intercept = float(np.median(y - slope * x))
    return slope, intercept


def expected_level(series: pd.Series, at: pd.Timestamp, history_end: pd.Timestamp, use_prophet: bool = True) -> tuple[float, str]:
    """Expected price at `at` from history up to `history_end` (exclusive of the window under test)."""
    hist = series[series.index <= history_end].dropna().tail(120)
    if len(hist) < 14:
        return float(hist.iloc[-1]) if len(hist) else float("nan"), "last"
    if use_prophet and len(hist) >= 60:
        try:
            from prophet import Prophet  # optional, heavy

            m = Prophet(weekly_seasonality=True, yearly_seasonality=len(hist) >= 365, daily_seasonality=False)
            m.fit(pd.DataFrame({"ds": hist.index, "y": np.log(hist.values)}))
            yhat = m.predict(pd.DataFrame({"ds": [at]}))["yhat"].iloc[0]
            return float(np.exp(yhat)), "prophet"
        except Exception:  # noqa: BLE001 — not installed or failed to fit
            pass
    x = (hist.index - hist.index[0]).days.to_numpy(dtype=float)
    y = np.log(hist.to_numpy(dtype=float))
    slope, intercept = _theil_sen(x, y)
    slope = float(np.clip(slope, -0.004, 0.004))  # cap drift at ±0.4 %/day so a trend can't explain a spike
    xa = float((at - hist.index[0]).days)
    return float(np.exp(intercept + slope * xa)), "theil-sen"


# ---------------- market spikes ----------------
@dataclass
class Spike:
    change_pct: float
    days: int
    window_start: pd.Timestamp
    window_end: pd.Timestamp
    z: float
    expected: float
    actual: float
    excess_pct: float  # actual vs seasonal/trend expectation
    baseline_method: str
    severity: str
    metrics: dict = field(default_factory=dict)


def detect_spike(series: pd.Series, horizons=(3, 7), min_change=8.0, z_threshold=3.5, use_prophet: bool = True) -> Spike | None:
    """series: daily median price of one market. Tests whether the last `h` days moved abnormally."""
    s = series.dropna().sort_index()
    s.index = pd.to_datetime(s.index)
    if len(s) < 40:
        return None
    logp = np.log(s)
    best: Spike | None = None
    end = s.index[-1]
    for h in horizons:
        start = end - pd.Timedelta(days=h)
        before = s[s.index <= start]
        if before.empty:
            continue
        ch = float((s.iloc[-1] / before.iloc[-1] - 1) * 100)
        # reference distribution: h-day log changes during the 90 days before the window
        ref = (logp - logp.shift(h)).loc[(logp.index > start - pd.Timedelta(days=97)) & (logp.index <= start)].to_numpy()
        z = float(robust_z(np.log(1 + ch / 100), ref))
        exp, method = expected_level(s, end, start, use_prophet)
        excess = float((s.iloc[-1] / exp - 1) * 100) if exp == exp and exp > 0 else ch
        if abs(ch) >= min_change and abs(z) >= z_threshold and abs(excess) >= min_change * 0.75:
            sev = "critical" if abs(ch) >= 20 else "warning" if abs(ch) >= 10 else "info"
            cand = Spike(round(ch, 2), h, start, end, round(z, 2), round(exp, 2), float(s.iloc[-1]), round(excess, 2), method, sev,
                         {"before": float(before.iloc[-1])})
            if best is None:
                best = cand  # horizons are tried shortest first: "+19 % in 3 days" says more than "+20 % in 7 days"
    return best


# ---------------- seller outliers (Isolation Forest) ----------------
def seller_features(obs: pd.DataFrame) -> pd.DataFrame:
    """obs columns: day, seller_id, price, market_median. Returns one row per seller-day with features."""
    df = obs.sort_values(["seller_id", "day"]).copy()
    df["rel"] = np.log(df["price"] / df["market_median"])
    g = df.groupby("seller_id")["price"]
    df["ret1"] = np.log(df["price"] / g.shift(1))
    df["ret7"] = np.log(df["price"] / g.shift(7))
    own = df.groupby("seller_id")["rel"].transform(lambda r: r.rolling(30, min_periods=7).median().shift(1))
    df["own_dev"] = df["rel"] - own
    return df.dropna(subset=["rel", "ret1", "ret7", "own_dev"])


def isolation_outliers(features: pd.DataFrame, recent_days: int = 7, contamination: float = 0.01, min_rel: float = 0.18,
                       seed: int = 42) -> pd.DataFrame:
    """Fit on all seller-days, return recent seller-days that are both isolated and materially off-market."""
    from sklearn.ensemble import IsolationForest

    if len(features) < 200:
        return features.iloc[0:0]
    cols = ["rel", "ret1", "ret7", "own_dev"]
    model = IsolationForest(n_estimators=200, contamination=contamination, random_state=seed)
    X = features[cols].to_numpy()
    model.fit(X)
    f = features.copy()
    f["iso_score"] = -model.score_samples(X)  # higher = more anomalous
    f["iso_flag"] = model.predict(X) == -1
    cutoff = f["day"].max() - pd.Timedelta(days=recent_days)
    return f[(f["day"] > cutoff) & f["iso_flag"] & (f["rel"].abs() >= min_rel)].sort_values("iso_score", ascending=False)
