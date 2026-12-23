"""Planted-effect tests for the statistics. Run: pytest -q tests/test_inference.py"""

import numpy as np
import pandas as pd
import pytest

from tenknots import inference
from tenknots.inference import estimate, gate


def season(seed, effect, drift=4.0, sd=4.0, rho=0.5, rate=19):
    """Made-up crossings for a full season: weather that carries over, a slow winter drift, and a known effect."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2025-10-01", "2026-05-31")
    z = [rng.normal()]
    for _ in idx[1:]:
        z.append(rho * z[-1] + np.sqrt(1 - rho**2) * rng.normal())
    rows, ship = [], 0
    for i, day in enumerate(idx):
        on = pd.Timestamp("2025-11-01") <= day < pd.Timestamp("2026-05-01")
        winter = drift * np.cos((day - pd.Timestamp("2026-01-20")).days / 365 * 2 * np.pi)
        for _ in range(rng.poisson(rate)):
            ship += 1
            length, inbound, out = (
                int(rng.choice([120, 200, 300])),
                rng.random() < 0.5,
                100 + rng.normal(0, 8),
            )
            rows.append(
                (
                    ship,
                    day.date(),
                    length,
                    inbound,
                    on,
                    False,
                    out + 10 + 3 * inbound + length / 60 + winter + sd * z[i] + effect * on + rng.normal(0, 9),
                    out,
                )
            )
    return pd.DataFrame(
        rows,
        columns=[
            "mmsi",
            "local_date",
            "length",
            "is_inbound",
            "rule_on",
            "near_switch",
            "in_elapsed_minutes_per_20nm",
            "out_elapsed_minutes_per_20nm",
        ],
    )


@pytest.mark.parametrize("windows,bias_limit", [(("on_switch",), 2.5), (("on_switch", "off_switch"), 1.5)])
def test_recovers_planted_effect(windows, bias_limit):
    r = [estimate(season(s, 30), windows=windows) for s in range(12)]
    assert abs(np.mean([x["effect"] for x in r]) - 30) < bias_limit
    assert sum(x["low"] <= 30 <= x["high"] for x in r) >= 10


def test_no_effect_is_not_found():
    r = [estimate(season(s, 0), windows=("on_switch", "off_switch")) for s in range(12)]
    assert sum(x["low"] > 0 or x["high"] < 0 for x in r) <= 2


def test_gate_never_sees_rule_on_rows():
    x = season(1, 30)
    assert gate(x[~x.rule_on])["detectable"] > 0
    with pytest.raises(AssertionError):
        gate(x)


def test_excluded_days_are_dropped():
    x = season(2, 30)
    full = estimate(x, windows=("on_switch", "off_switch"))
    cut = estimate(x, windows=("on_switch", "off_switch"), exclude=pd.date_range("2026-04-05", "2026-04-20"))
    assert full["days"] - cut["days"] == 16


def test_slow_crawl_is_under_2_knots_in_either_band():
    x = pd.DataFrame({"in_elapsed_minutes_per_20nm": [600, 601, 120], "out_elapsed_minutes_per_20nm": [120, 120, 601]})
    assert inference.slow_crawl(x).tolist() == [False, True, True]


def test_gate_measures_noise_without_the_excluded_days():
    x = season(3, 0)
    x = x[~x.rule_on & (pd.to_datetime(x.local_date) < "2025-11-01")].copy()
    wild = pd.Timestamp("2025-10-15").date()
    x.loc[x.local_date == wild, "in_elapsed_minutes_per_20nm"] += 500  # one wild day
    assert gate(x, exclude=[wild])["sd_day"] < gate(x)["sd_day"] / 2


def test_rule_on_days_follow_each_windows_season():
    idx = pd.to_datetime(["2025-10-31", "2025-11-01", "2026-04-30", "2026-05-01", "2024-04-30", "2024-05-01"])
    win = ["on_switch", "on_switch", "off_switch", "off_switch", "off_switch_2024", "off_switch_2024"]
    assert inference.rule_on_days(idx, win).tolist() == [False, True, True, False, True, False]
