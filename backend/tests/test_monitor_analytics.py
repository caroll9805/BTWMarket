"""Index, anomaly, change-point and fake-discount logic on synthetic series with known answers."""
import numpy as np
import pandas as pd
import pytest

pytest.importorskip("sklearn")

from app.monitor.analytics.anomalies import detect_spike, isolation_outliers, robust_z, seller_features  # noqa: E402
from app.monitor.analytics.changepoint import cusum_up, detect_coordinated  # noqa: E402
from app.monitor.analytics.discounts import detect_fake_discount, regional_gaps  # noqa: E402
from app.monitor.analytics.index import change, laspeyres  # noqa: E402

DAYS = pd.date_range("2026-06-01", periods=120, freq="D")


def noisy(level, n=120, sd=0.004, seed=0, drift=0.0):
    rng = np.random.default_rng(seed)
    return level * np.exp(np.cumsum(rng.normal(drift, sd, n)) * 0.3)


# ---------- index ----------
def test_laspeyres_known_values():
    prices = pd.DataFrame({"a": [10.0, 11.0, 12.0], "b": [100.0, 100.0, 90.0]}, index=pd.date_range("2026-01-01", periods=3))
    qty = {"a": 10, "b": 1}  # base cost = 100 + 100 = 200
    r = laspeyres(prices, qty)
    assert list(r.series.round(2)) == [100.0, 105.0, 105.0]  # (110+100)/200, (120+90)/200
    assert r.weights["a"] == pytest.approx(0.5)
    assert r.relatives["b"].iloc[-1] == pytest.approx(90.0)


def test_laspeyres_handles_missing_and_base_gaps():
    prices = pd.DataFrame({"a": [10.0, np.nan, 12.0], "b": [np.nan, 50.0, 50.0]}, index=pd.date_range("2026-01-01", periods=3))
    r = laspeyres(prices, {"a": 1, "b": 1}, base_day="2026-01-01")
    assert list(r.series.round(2)) == [100.0, 100.0, 120.0]  # b had no base price → excluded; a's gap carried forward
    assert change(r.series, 2) == pytest.approx(20.0)


# ---------- robust z ----------
def test_robust_z_ignores_past_outliers():
    ref = np.r_[np.random.default_rng(1).normal(0, 1, 200), [40, 50, 60]]
    assert robust_z(4.0, ref) > 3.5  # std-based z would be diluted by the 40-60 outliers
    assert abs(robust_z(0.0, ref)) < 0.5


# ---------- spikes ----------
def test_detects_25pct_spike_in_3_days():
    p = noisy(330_000, seed=2)
    p[-3:] = p[-4] * np.array([1.08, 1.17, 1.25])
    sp = detect_spike(pd.Series(p, index=DAYS), use_prophet=False)
    assert sp is not None and sp.days == 3
    assert sp.change_pct == pytest.approx(25, abs=1.5) and sp.severity == "critical" and sp.z > 3.5


def test_no_spike_on_normal_noise_or_slow_inflation():
    assert detect_spike(pd.Series(noisy(22_000, seed=3), index=DAYS), use_prophet=False) is None
    slow = 22_000 * np.exp(np.linspace(0, 0.03, 120))  # +3 % over four months
    assert detect_spike(pd.Series(slow, index=DAYS), use_prophet=False) is None


# ---------- CUSUM & coordination ----------
def test_cusum_finds_onset():
    x = np.log(np.r_[np.full(60, 100.0) * (1 + np.random.default_rng(4).normal(0, 0.002, 60)), np.linspace(100, 125, 8), np.full(10, 125.0)])
    cp = cusum_up(x)
    assert cp is not None and 59 <= cp.onset <= 62
    assert cusum_up(np.log(np.full(80, 100.0))) is None


def _market(n_sellers=6, movers=(0, 1, 2, 3), onset=105, jump=0.25, seed=5):
    rng = np.random.default_rng(seed)
    cols = {}
    for s in range(n_sellers):
        base = 330_000 * (1 + rng.normal(0, 0.02))
        p = base * (1 + rng.normal(0, 0.003, len(DAYS)))
        if s in movers:
            d = onset + rng.integers(0, 2)
            p[d:] *= np.linspace(1, 1 + jump, 3).tolist() + [1 + jump] * (len(DAYS) - d - 3)
        cols[f"s{s}"] = p
    return pd.DataFrame(cols, index=DAYS)


def test_detects_coordinated_rise():
    c = detect_coordinated(_market())
    assert c is not None
    assert set(c.sellers) == {"s0", "s1", "s2", "s3"} and c.sync_spread_days <= 3
    assert c.median_change_pct == pytest.approx(25, abs=3)


def test_single_mover_is_not_coordination():
    assert detect_coordinated(_market(movers=(0,))) is None
    assert detect_coordinated(_market(movers=())) is None


def test_staggered_rises_are_not_synchronized():
    df = _market(movers=())
    for i, c in enumerate(["s0", "s1", "s2", "s3"]):
        df.loc[DAYS[60 + i * 15]:, c] *= 1.2  # months apart: ordinary repricing
    assert detect_coordinated(df) is None


# ---------- isolation forest ----------
def test_isolation_forest_flags_lone_overpricer():
    df = _market(n_sellers=8, movers=())
    df.loc[DAYS[-4]:, "s5"] *= 1.45
    long = df.reset_index(names="day").melt(id_vars="day", var_name="seller_id", value_name="price")
    long["market_median"] = long.groupby("day")["price"].transform("median")
    out = isolation_outliers(seller_features(long))
    assert not out.empty and set(out["seller_id"]) == {"s5"}


# ---------- fake discounts ----------
def _listing(prices, olds):
    return pd.DataFrame({"day": DAYS[: len(prices)], "price": prices, "old_price": olds})


def test_fake_discount_after_markup():
    prices = [22_000.0] * 90 + [28_600.0] * 10 + [23_000.0] * 5  # +30 % then "−20 %"
    olds = [np.nan] * 100 + [28_750.0] * 5
    fd = detect_fake_discount(_listing(prices, olds))
    assert fd is not None
    assert fd.claimed_pct == pytest.approx(20, abs=0.5)
    assert fd.real_pct < 0  # the "discounted" price is above what it used to cost
    assert fd.raised_pct == pytest.approx(30, abs=1)


def test_genuine_discount_is_not_flagged():
    prices = [22_000.0] * 100 + [18_700.0] * 5  # real 15 % cut
    olds = [np.nan] * 100 + [22_000.0] * 5
    assert detect_fake_discount(_listing(prices, olds)) is None


def test_regional_gaps():
    gaps = regional_gaps({"A": 100, "B": 101, "C": 99, "D": 100, "E": 120, "F": 80})
    assert set(gaps) == {"E", "F"} and gaps["E"] == pytest.approx(20)
