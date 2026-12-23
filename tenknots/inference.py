"""Effect of the 10-knot rule on trip time, with honest uncertainty.

Input: rows of fct_zone_crossing for one ship group in one zone, as pandas.
A "window" is the run of days around one switch:
    on_switch  = 2025-10-01 .. 2025-11-08   (rule turns on 2025-11-01)
    off_switch = 2026-04-01 .. 2026-05-31   (rule turns off 2026-05-01)
"""

import numpy as np
import pandas as pd

# A crossing under 2 knots on average in either band (20 nm in over 600 minutes) is a crawl. Same rule as
# dbt's is_slow_crawl. Kept in the data; the season estimate leaves crawls out (DESIGN.md amendment), and the
# first window's published estimate is unchanged (it kept them).
SLOW_CRAWL_MINUTES = 600


def slow_crawl(x, outcome="elapsed_minutes_per_20nm"):
    return (x["in_" + outcome] > SLOW_CRAWL_MINUTES) | (x["out_" + outcome] > SLOW_CRAWL_MINUTES)


WINDOWS = {
    "on_switch": ("2025-10-01", "2025-11-08"),
    "off_switch": ("2026-04-01", "2026-05-31"),
    "off_switch_2024": ("2024-04-01", "2024-05-31"),  # the 2024 extension (DESIGN.md amendment)
}
# When the rule was on, for each window's season: [on, off) in local dates.
RULE_ON = {
    "on_switch": ("2025-11-01", "2026-05-01"),
    "off_switch": ("2025-11-01", "2026-05-01"),
    "off_switch_2024": ("2023-11-01", "2024-05-01"),
}


def rule_on_days(idx, windows) -> np.ndarray:
    """Whether the rule was on, day by day, for days labelled with their window."""
    a = np.array([RULE_ON[w][0] for w in windows], dtype="datetime64[D]")
    b = np.array([RULE_ON[w][1] for w in windows], dtype="datetime64[D]")
    d = np.asarray(idx, dtype="datetime64[D]")
    return (d >= a) & (d < b)


def daily_series(x, outcome="elapsed_minutes_per_20nm", windows=("on_switch",), exclude=(), min_crossings=3):
    """One row per local day: average inside-minus-outside, adjusted for direction and ship length."""
    d = x[~x["near_switch"]].copy()
    d["local_date"] = pd.to_datetime(d["local_date"])
    d["gap"] = d["in_" + outcome] - d["out_" + outcome]
    d["cell"] = d["is_inbound"].astype(str) + "_" + pd.cut(d["length"], [0, 150, 250, 999]).astype(str)
    out = []
    for w in windows:
        a, b = map(pd.Timestamp, WINDOWS[w])
        k = d[d["local_date"].between(a, b)].copy()
        k["adj"] = k["gap"] - k["cell"].map(k[~k["rule_on"]].groupby("cell")["gap"].mean())
        k = k.dropna(subset=["adj"])
        g = k.groupby("local_date")
        day = g["adj"].agg(["mean", "size"]).join(g["rule_on"].max())
        s = k.groupby(["local_date", "mmsi"])["adj"].agg(["mean", "size"]).reset_index()
        s["w"] = s["size"] / s.groupby("local_date")["size"].transform("sum")
        s["r"] = s["mean"] - s["local_date"].map(day["mean"])
        day["noise_var"] = (s["w"] ** 2 * s["r"] ** 2).groupby(s["local_date"]).sum()
        day["window"] = w
        out.append(day[day["size"] >= min_crossings])
    out = pd.concat(out)
    return out[~out.index.isin(pd.to_datetime(list(exclude)))]


def design(idx, on, window, trend=True):
    """Columns: rule effect first, then a level and a slope per window, then day-of-week.

    The slope matters: without it, ordinary seasonal drift is mistaken for the rule.
    """
    dow = pd.get_dummies(idx.dayofweek).iloc[:, 1:].to_numpy(float)
    lev = pd.get_dummies(np.asarray(window)).to_numpy(float)
    cols = [np.asarray(on, float), lev, dow]
    if trend:
        t = (idx - idx.min()).days.to_numpy(float)
        t = np.column_stack([np.where(lev[:, j] > 0, t - t[lev[:, j] > 0].mean(), 0) for j in range(lev.shape[1])])
        cols.append(t / 30)
    return np.column_stack(cols)


def newey_west(X, Y, day, L):
    """Newey-West on real calendar days, so missing days are not treated as neighbours."""
    Y = np.asarray(Y, float).reshape(len(X), -1)
    XtXi = np.linalg.pinv(X.T @ X)
    B = XtXi @ X.T @ Y
    score = (X @ XtXi)[:, 0][:, None] * (Y - X @ B)
    full = np.zeros((day.max() - day.min() + 1, Y.shape[1]))
    full[day - day.min()] = score
    v = (full**2).sum(0)
    for lag in range(1, L + 1):
        v += 2 * (1 - lag / (L + 1)) * (full[lag:] * full[:-lag]).sum(0)
    n, k = X.shape
    return B[0], np.sqrt(np.maximum(v, 1e-12) * n / (n - k))


def rule_off_noise(daily):
    """Split rule-off day-to-day variance into real day shocks and crossing noise."""
    tot, noi, cov, cnt = 0.0, 0.0, 0.0, 0
    pairs = 0
    for _, o in daily[~daily["rule_on"].astype(bool)].groupby("window"):
        y = o["mean"] - o["mean"].mean()
        tot += (y**2).sum()
        noi += o["noise_var"].sum()
        cnt += len(o)
        nxt = y.reindex(o.index + pd.Timedelta(days=1)).to_numpy()
        ok = ~np.isnan(nxt)
        cov += (y.to_numpy()[ok] * nxt[ok]).sum()
        pairs += ok.sum()
    total, noise = tot / max(cnt - 1, 1), noi / cnt
    day_var = max(total - noise, 0.0)
    rho = (cov / max(pairs, 1)) / day_var if day_var > 0 else 0.0
    return {"sd_day": day_var**0.5, "sd_noise": noise**0.5, "rho_plan": float(np.clip(rho, 0.5, 0.8))}


def calibrate(X, day, L, noise, sims=20000, seed=1):
    """Cutoff with a true 5% false-positive rate, and the effect detectable 80% of the time."""
    rng, r = np.random.default_rng(seed), noise["rho_plan"]
    T = day.max() - day.min() + 1
    z = np.empty((T, sims))
    z[0] = rng.normal(size=sims)
    for t in range(1, T):
        z[t] = r * z[t - 1] + np.sqrt(1 - r * r) * rng.normal(size=sims)
    Y = noise["sd_day"] * z[day - day.min()] + noise["sd_noise"] * rng.normal(size=(len(X), sims))
    b, se = newey_west(X, Y, day, L)
    crit = float(np.quantile(np.abs(b / se), 0.95))
    lo, hi = 0.0, 1000.0
    for _ in range(45):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if (np.abs(b + m) > crit * se).mean() < 0.8 else (lo, m)
    return crit, hi


def _lags(n):
    return int(np.ceil(0.75 * n ** (1 / 3)))


def _days(idx):
    return (idx - idx.min()).days.to_numpy()


def estimate(x, trend=True, **kw):
    """Full estimate. Use only after DESIGN.md is committed."""
    d = daily_series(x, **kw)
    X = design(d.index, d["rule_on"], d["window"], trend)
    day = _days(d.index)
    L = _lags(len(d))
    noise = rule_off_noise(d)
    crit, mde = calibrate(X, day, L, noise)
    b, se = newey_west(X, d["mean"], day, L)
    b, se = float(b[0]), float(se[0])
    return {
        "days": len(d),
        "days_on": int(d["rule_on"].sum()),
        "effect": b,
        "low": b - crit * se,
        "high": b + crit * se,
        "cutoff": crit,
        "detectable": mde,
        **noise,
    }


def gate(october, windows=("on_switch",), exclude=(), trend=True, **kw):
    """Detectable effect from rule-off rows only, so rule-on results stay unseen."""
    assert not october["rule_on"].any(), "rule-off rows only"
    noise = rule_off_noise(daily_series(october, windows=windows, exclude=exclude, **kw))
    idx, win = [], []
    for w in windows:
        r = pd.date_range(*WINDOWS[w])
        idx.append(r)
        win += [w] * len(r)
    idx = idx[0].append(idx[1:]) if len(idx) > 1 else idx[0]
    keep = ~idx.isin(pd.to_datetime(list(exclude)))
    idx, win = idx[keep], np.asarray(win)[keep]
    on = rule_on_days(idx, win)
    crit, mde = calibrate(design(idx, on, win, trend), _days(idx), _lags(len(idx)), noise)
    return {"cutoff": crit, "detectable": mde, **noise}
