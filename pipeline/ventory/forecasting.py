"""Time-series forecasting: LightGBM quantile models for ingredient depletion (-> exact stockout
hour) and Prophet for store-level order demand."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from .catalog import INGREDIENT_IDS
from .simulator import expected_orders_per_hour, expected_usage_per_order

logging.getLogger("cmdstanpy").setLevel(logging.WARNING)
logging.getLogger("prophet").setLevel(logging.WARNING)

FEATURES = ["ing_code", "hour", "dow", "is_weekend", "lag_1", "lag_24", "lag_48", "lag_168", "roll_24_lag24"]
QUANTILES = {"p10": 0.1, "p90": 0.9}
ING_CODE = {i: n for n, i in enumerate(INGREDIENT_IDS)}


def synthesize_history(end: datetime, days: int, rng: np.random.Generator, profile: list[float] | None = None,
                       weekend_boost: float = 1.0, menu=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Backfill `days` of hourly ingredient consumption + store orders ending at `end` (exclusive)."""
    usage = expected_usage_per_order(menu)
    hours = pd.date_range(end - timedelta(days=days), end - timedelta(hours=1), freq="h")
    orders, rows = [], []
    for ts in hours:
        n = rng.poisson(expected_orders_per_hour(ts.to_pydatetime(), profile, weekend_boost))
        orders.append({"ts": ts, "orders": float(n)})
        for ing_id, per_order in usage.items():
            qty = n * per_order * float(rng.lognormal(0, 0.12)) if n else 0.0
            rows.append({"ts": ts, "ingredient_id": ing_id, "qty": round(qty, 4)})
    return pd.DataFrame(rows), pd.DataFrame(orders)


def _frame(hist: pd.DataFrame) -> pd.DataFrame:
    df = hist.pivot_table(index="ts", columns="ingredient_id", values="qty", aggfunc="sum").sort_index()
    df = df.asfreq("h", fill_value=0.0)
    return df.reindex(columns=INGREDIENT_IDS, fill_value=0.0)


def _features(wide: pd.DataFrame, target_ts: pd.DatetimeIndex) -> pd.DataFrame:
    """Features for each (target hour, ingredient) using only values strictly before target."""
    out = []
    for ing in INGREDIENT_IDS:
        s = wide[ing]
        f = pd.DataFrame(index=target_ts)
        f["ing_code"] = ING_CODE[ing]
        f["hour"] = target_ts.hour
        f["dow"] = target_ts.dayofweek
        f["is_weekend"] = (target_ts.dayofweek >= 5).astype(int)
        for lag in (1, 24, 48, 168):
            f[f"lag_{lag}"] = s.reindex(target_ts - pd.Timedelta(hours=lag)).to_numpy()
        roll = s.rolling(24, min_periods=12).mean()
        f["roll_24_lag24"] = roll.reindex(target_ts - pd.Timedelta(hours=24)).to_numpy()
        f["ingredient_id"] = ing
        f["y"] = s.reindex(target_ts).to_numpy()
        out.append(f)
    return pd.concat(out)


@dataclass
class ForecastMetrics:
    mae: float
    wape: float
    coverage_p10_p90: float
    train_rows: int
    holdout_hours: int
    train_seconds: float
    feature_importance: dict[str, float] = field(default_factory=dict)


class DepletionForecaster:
    """Global LightGBM model across ingredients (categorical code) with p10/p50/p90 heads."""

    def __init__(self, n_estimators: int = 220, learning_rate: float = 0.05, num_leaves: int = 31):
        self.params = dict(n_estimators=n_estimators, learning_rate=learning_rate, num_leaves=num_leaves,
                           min_child_samples=10, subsample=0.9, subsample_freq=1, colsample_bytree=0.9,
                           verbose=-1, n_jobs=2)
        self.models: dict[str, object] = {}
        self.metrics: ForecastMetrics | None = None
        self.version = 0
        self.trained_at: datetime | None = None

    def _fit_models(self, X: pd.DataFrame, y: pd.Series) -> dict[str, object]:
        import lightgbm as lgb

        models = {"p50": lgb.LGBMRegressor(objective="quantile", alpha=0.5, **self.params)}
        for name, alpha in QUANTILES.items():
            models[name] = lgb.LGBMRegressor(objective="quantile", alpha=alpha, **self.params)
        for m in models.values():
            m.fit(X, y, categorical_feature=["ing_code"])
        return models

    def fit(self, hist: pd.DataFrame, holdout_hours: int = 48, now: datetime | None = None) -> ForecastMetrics:
        t0 = time.perf_counter()
        wide = _frame(hist)
        idx = wide.index[168 + 24:]
        if len(idx) <= holdout_hours:
            raise ValueError(f"history too short: need more than {holdout_hours} usable hours, got {len(idx)}")
        feats = _features(wide, idx).dropna()
        cutoff = idx[-holdout_hours]
        train, test = feats[feats.index < cutoff], feats[feats.index >= cutoff]
        hold = self._fit_models(train[FEATURES], train["y"])
        p50 = np.clip(hold["p50"].predict(test[FEATURES]), 0, None)
        p10 = hold["p10"].predict(test[FEATURES])
        p90 = hold["p90"].predict(test[FEATURES])
        mae = float(np.mean(np.abs(p50 - test["y"])))
        wape = float(np.sum(np.abs(p50 - test["y"])) / max(np.sum(test["y"]), 1e-9))
        cov = float(np.mean((test["y"] >= p10) & (test["y"] <= p90)))
        self.models = self._fit_models(feats[FEATURES], feats["y"])  # refit on all data
        imp = self.models["p50"].booster_.feature_importance(importance_type="gain")
        total = float(np.sum(imp)) or 1.0
        self.version += 1
        self.trained_at = now
        self.metrics = ForecastMetrics(
            mae=round(mae, 4), wape=round(wape, 4), coverage_p10_p90=round(cov, 4), train_rows=int(len(feats)),
            holdout_hours=holdout_hours, train_seconds=round(time.perf_counter() - t0, 3),
            feature_importance={f: round(float(v) / total, 4) for f, v in zip(FEATURES, imp)},
        )
        return self.metrics

    def forecast(self, hist: pd.DataFrame, origin: datetime, horizon: int = 36) -> pd.DataFrame:
        """Recursive multi-step forecast from the hour containing `origin` (vectorised over
        ingredients, numpy lag lookups). Returns long frame [ts, ingredient_id, p10, p50, p90]."""
        if not self.models:
            raise RuntimeError("model not trained")
        wide = _frame(hist)
        start = pd.Timestamp(origin).floor("h")
        wide = wide[wide.index < start]
        gap = pd.date_range(wide.index[-1] + pd.Timedelta(hours=1), start - pd.Timedelta(hours=1), freq="h") \
            if len(wide) and wide.index[-1] < start - pd.Timedelta(hours=1) else pd.DatetimeIndex([])
        W = np.vstack([wide.to_numpy(), np.zeros((len(gap) + horizon, len(INGREDIENT_IDS)))])
        t0 = len(wide) + len(gap)
        future = pd.date_range(start, periods=horizon, freq="h")
        codes = np.array([ING_CODE[i] for i in INGREDIENT_IDS])
        results = []
        for step, ts in enumerate(future):
            t = t0 + step
            X = pd.DataFrame({
                "ing_code": codes, "hour": ts.hour, "dow": ts.dayofweek, "is_weekend": int(ts.dayofweek >= 5),
                "lag_1": W[t - 1], "lag_24": W[t - 24], "lag_48": W[t - 48], "lag_168": W[t - 168],
                "roll_24_lag24": W[t - 47:t - 23].mean(axis=0),
            })[FEATURES]
            p50 = np.clip(self.models["p50"].predict(X), 0, None)
            p10 = np.clip(self.models["p10"].predict(X), 0, None)
            p90 = np.clip(self.models["p90"].predict(X), 0, None)
            W[t] = p50
            results.append(pd.DataFrame({"ts": ts, "ingredient_id": INGREDIENT_IDS,
                                         "p10": np.minimum(p10, p50), "p50": p50, "p90": np.maximum(p90, p50)}))
        return pd.concat(results, ignore_index=True)


def stockout_eta(on_hand: float, forecast: pd.DataFrame, now: datetime,
                 arrivals: list[tuple[datetime, float]] | None = None, column: str = "p50") -> datetime | None:
    """Walk the hourly forecast, consuming stock (pro-rated within the current hour), adding any
    scheduled arrivals. Returns the interpolated timestamp stock hits zero, or None in horizon."""
    stock = on_hand
    pending = iter(sorted((t, q) for t, q in arrivals or [] if t >= now))
    arrival = next(pending, None)
    for row in forecast.sort_values("ts").itertuples(index=False):
        cursor = max(row.ts.to_pydatetime(), now)
        end = row.ts.to_pydatetime() + timedelta(hours=1)
        rate = max(0.0, float(getattr(row, column)))
        while cursor < end:
            boundary = min(end, max(cursor, arrival[0])) if arrival else end
            usage = rate * (boundary - cursor).total_seconds() / 3600
            if rate and usage > 0 and stock <= usage:
                return cursor + timedelta(hours=max(0.0, stock) / rate)
            stock -= usage
            cursor = boundary
            if arrival and arrival[0] <= cursor:
                stock += arrival[1]
                arrival = next(pending, None)
    return None


class DemandProphet:
    """Prophet model on hourly store orders (daily + weekly seasonality)."""

    def __init__(self):
        self.model = None
        self.trained_at: datetime | None = None
        self.train_seconds = 0.0
        self.mape: float | None = None

    def fit(self, orders: pd.DataFrame, now: datetime | None = None) -> None:
        from prophet import Prophet

        t0 = time.perf_counter()
        df = orders.rename(columns={"orders": "y"}).copy()
        ts = pd.to_datetime(df["ts"])
        if getattr(ts.dt, "tz", None) is not None:
            ts = ts.dt.tz_localize(None)
        df["ds"] = ts
        df = df[["ds", "y"]].tail(24 * 21)
        m = Prophet(daily_seasonality=20, weekly_seasonality=True, yearly_seasonality=False,
                    seasonality_mode="multiplicative", interval_width=0.8)
        m.fit(df)
        fitted = m.predict(df[["ds"]])
        mask = df["y"].to_numpy() > 3
        self.mape = float(np.mean(np.abs(fitted["yhat"].to_numpy()[mask] - df["y"].to_numpy()[mask])
                                  / df["y"].to_numpy()[mask])) if mask.any() else None
        self.model, self.trained_at = m, now
        self.train_seconds = round(time.perf_counter() - t0, 3)

    def forecast(self, origin: datetime, horizon: int = 24) -> pd.DataFrame:
        if self.model is None:
            raise RuntimeError("prophet not trained")
        start = pd.Timestamp(origin).floor("h").tz_localize(None)
        fut = pd.DataFrame({"ds": pd.date_range(start, periods=horizon, freq="h")})
        fc = self.model.predict(fut)
        return pd.DataFrame({"ts": fc["ds"], "yhat": fc["yhat"].clip(lower=0),
                             "lower": fc["yhat_lower"].clip(lower=0), "upper": fc["yhat_upper"].clip(lower=0)})


def calendar_forecast(hist: pd.DataFrame, origin: datetime, horizon: int = 36) -> pd.DataFrame:
    """Empirical conditional quantiles by ingredient, hour and weekday/weekend in this store."""
    start = pd.Timestamp(origin).floor("h")
    past = hist.loc[hist.ts < start].copy()
    if past.empty:
        raise ValueError("Calendar forecast requires completed hourly history")
    past["hour"] = past.ts.dt.hour
    past["weekend"] = past.ts.dt.dayofweek >= 5
    grid = pd.MultiIndex.from_product(
        [pd.date_range(start, periods=horizon, freq="h"), INGREDIENT_IDS],
        names=["ts", "ingredient_id"],
    ).to_frame(index=False)
    grid["hour"] = grid.ts.dt.hour
    grid["weekend"] = grid.ts.dt.dayofweek >= 5
    bands = ["p10", "p50", "p90"]
    # Back off to hour, then ingredient alone when a calendar bucket is missing.
    for keys in (["ingredient_id", "hour", "weekend"], ["ingredient_id", "hour"], ["ingredient_id"]):
        stats = past.groupby(keys).qty.quantile([0.1, 0.5, 0.9]).unstack()
        stats.columns = bands
        values = grid[keys].join(stats, on=keys)[bands]
        grid[bands] = grid[bands].fillna(values) if "p50" in grid else values
    grid[bands] = grid[bands].fillna(0.0).clip(lower=0)
    return grid[["ts", "ingredient_id", *bands]]


def poisson_forecast(hist, orders, origin, horizon=36, menu=None):
    """Forecast store traffic, convert to ingredient draw, and calibrate with recent errors."""
    from sklearn.linear_model import PoissonRegressor
    from threadpoolctl import threadpool_limits

    start = pd.Timestamp(origin).floor("h")
    counts = orders.loc[orders.ts < start].set_index("ts").orders.sort_index()
    usage = hist.loc[hist.ts < start].pivot_table(index="ts", columns="ingredient_id", values="qty", aggfunc="sum")
    counts = counts.loc[counts.index.intersection(usage.index)]
    if len(counts) < 48:
        return calendar_forecast(hist, start, horizon)
    usage = usage.reindex(index=counts.index, columns=INGREDIENT_IDS).fillna(0)
    prior = pd.Series(expected_usage_per_order(menu)).reindex(INGREDIENT_IDS).to_numpy()

    def features(hours):
        return np.column_stack((np.eye(24)[hours.hour], hours.dayofweek >= 5))

    def project(train, future):
        y = counts.iloc[:train]
        # One prior order keeps ingredient rates defined during quiet periods.
        rates = (usage.iloc[:train].sum().to_numpy() + prior) / (y.sum() + 1)
        if y.sum() == 0:
            traffic = np.zeros(len(future))
        else:
            model = PoissonRegressor(alpha=0.01, max_iter=200)
            with threadpool_limits(limits=1):
                model.fit(features(y.index), y)
                traffic = model.predict(features(future))
        return traffic[:, None] * rates, np.sqrt(1 + traffic[:, None]) * rates

    # Estimate forecast errors on later, unseen hours before refitting at the live origin.
    split = len(counts) - min(96, len(counts) // 3)
    center, scale = project(split, counts.index[split:])
    residuals = (usage.iloc[split:].to_numpy() - center) / np.maximum(scale, 1e-8)
    errors = np.quantile(residuals, [0.1, 0.5, 0.9], axis=0)
    hours = pd.date_range(start, periods=horizon, freq="h")
    center, scale = project(len(counts), hours)
    grid = pd.MultiIndex.from_product([hours, INGREDIENT_IDS], names=["ts", "ingredient_id"]).to_frame(index=False)
    for name, error in zip(("p10", "p50", "p90"), errors):
        grid[name] = np.maximum(center + error * scale, 0).ravel()
    return grid
