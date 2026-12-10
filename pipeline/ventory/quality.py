"""In-process data-quality checks for the bronze/silver/dbt layers.

This is intentionally lightweight (pandas, no external service) so the live app can run the
same discipline on a laptop: freshness, volume, uniqueness, validity, referential integrity
and range checks, with error/warn severities and a pass/fail score.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any

import pandas as pd


def _safe(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return "n/a"
        return f"{value:.4g}"
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return str(value)


def _add(results: list[dict], *, name: str, table: str, check: str, severity: str,
         passed: bool, observed: Any, expected: Any, detail: str = "") -> None:
    status = "pass" if passed else ("warn" if severity == "warn" else "fail")
    results.append({
        "name": name, "table": table, "check": check, "severity": severity,
        "status": status, "observed": _safe(observed), "expected": _safe(expected), "detail": detail,
    })


def _columns(df: pd.DataFrame, needed: list[str]) -> bool:
    return all(c in df.columns for c in needed)


def _ts(value: Any) -> pd.Timestamp | None:
    try:
        ts = pd.Timestamp(value)
        return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")
    except Exception:
        return None


def run_quality_checks(sources: dict[str, pd.DataFrame], models: dict[str, pd.DataFrame],
                       seeds: dict[str, pd.DataFrame], now: datetime) -> dict:
    """Return {checks, score, passed, failed, warnings, checked_at} for one dbt run."""
    results: list[dict] = []
    now_ts = _ts(now) or pd.Timestamp.now(tz="UTC")

    pos = sources.get("pos_order_lines", pd.DataFrame())
    iot = sources.get("iot_scale_readings", pd.DataFrame())
    silver = sources.get("merged_inventory_events", pd.DataFrame())
    menu = seeds.get("menu_items", pd.DataFrame())
    ingredients = seeds.get("ingredients", pd.DataFrame())

    # ---- bronze: volume + schema ------------------------------------------
    _add(results, name="pos_rows", table="bronze.pos_order_lines", check="row_count", severity="error",
         passed=len(pos) > 0, observed=len(pos), expected="> 0")
    _add(results, name="pos_schema", table="bronze.pos_order_lines", check="required_columns", severity="error",
         passed=_columns(pos, ["line_id", "item_id", "qty", "net_amount", "event_ts"]),
         observed=", ".join(pos.columns[:6]), expected="line_id, item_id, qty, net_amount, event_ts")
    _add(results, name="iot_rows", table="bronze.iot_scale_readings", check="row_count", severity="error",
         passed=len(iot) > 0, observed=len(iot), expected="> 0")
    _add(results, name="silver_rows", table="silver.merged_inventory_events", check="row_count", severity="warn",
         passed=len(silver) > 0, observed=len(silver), expected="> 0")

    # ---- freshness --------------------------------------------------------
    if len(pos) and _columns(pos, ["event_ts"]):
        last = pd.to_datetime(pos["event_ts"], errors="coerce", utc=True).max()
        _add(results, name="pos_freshness", table="bronze.pos_order_lines", check="freshness", severity="error",
             passed=bool(pd.notna(last) and last >= now_ts - timedelta(hours=2)),
             observed=last, expected=f">= {now_ts - timedelta(hours=2)}")
    else:
        _add(results, name="pos_freshness", table="bronze.pos_order_lines", check="freshness", severity="error",
             passed=False, observed="n/a", expected="last event within 2h")
    if len(iot) and _columns(iot, ["event_ts"]):
        last = pd.to_datetime(iot["event_ts"], errors="coerce", utc=True).max()
        _add(results, name="iot_freshness", table="bronze.iot_scale_readings", check="freshness", severity="warn",
             passed=bool(pd.notna(last) and last >= now_ts - timedelta(hours=2)),
             observed=last, expected=f">= {now_ts - timedelta(hours=2)}")

    # ---- uniqueness + validity -------------------------------------------
    if _columns(pos, ["line_id"]):
        dupes = int(pos["line_id"].duplicated().sum())
        _add(results, name="pos_line_id_unique", table="bronze.pos_order_lines", check="uniqueness",
             severity="error", passed=dupes == 0, observed=f"{dupes} duplicates", expected="0 duplicates")
    if _columns(pos, ["qty", "net_amount", "discount_pct"]):
        bad_qty = int((pd.to_numeric(pos["qty"], errors="coerce") <= 0).sum())
        bad_net = int((pd.to_numeric(pos["net_amount"], errors="coerce") < 0).sum())
        bad_disc = int(((pd.to_numeric(pos["discount_pct"], errors="coerce") < 0) |
                        (pd.to_numeric(pos["discount_pct"], errors="coerce") > 1)).sum())
        _add(results, name="pos_qty_positive", table="bronze.pos_order_lines", check="accepted_values",
             severity="error", passed=bad_qty == 0, observed=bad_qty, expected="0 rows with qty <= 0")
        _add(results, name="pos_net_nonnegative", table="bronze.pos_order_lines", check="accepted_values",
             severity="error", passed=bad_net == 0, observed=bad_net, expected="0 rows with net_amount < 0")
        _add(results, name="pos_discount_range", table="bronze.pos_order_lines", check="accepted_values",
             severity="warn", passed=bad_disc == 0, observed=bad_disc, expected="0 <= discount_pct <= 1")
    if _columns(iot, ["weight_kg", "temperature_c"]):
        w = pd.to_numeric(iot["weight_kg"], errors="coerce")
        t = pd.to_numeric(iot["temperature_c"], errors="coerce")
        _add(results, name="iot_weight_range", table="bronze.iot_scale_readings", check="range",
             severity="error", passed=bool(((w >= 0) & (w <= 500)).all()), observed=w.max(),
             expected="0 <= weight_kg <= 500")
        _add(results, name="iot_temp_range", table="bronze.iot_scale_readings", check="range",
             severity="error", passed=bool(((t >= -30) & (t <= 60)).all()), observed=t.max(),
             expected="-30 <= temperature_c <= 60")

    # ---- referential integrity -------------------------------------------
    if len(menu) and _columns(menu, ["item_id"]) and _columns(pos, ["item_id"]):
        unknown = set(pos["item_id"].dropna().astype(str)) - set(menu["item_id"].dropna().astype(str))
        _add(results, name="pos_item_referential", table="bronze.pos_order_lines", check="referential",
             severity="error", passed=not unknown, observed=f"{len(unknown)} unknown",
             expected="all item_id in menu_items", detail=", ".join(sorted(unknown)[:5]))
    if len(ingredients) and _columns(ingredients, ["ingredient_id"]) and _columns(silver, ["ingredient_id"]):
        unknown = set(silver["ingredient_id"].dropna().astype(str)) - set(
            ingredients["ingredient_id"].dropna().astype(str))
        _add(results, name="silver_ingredient_referential", table="silver.merged_inventory_events",
             check="referential", severity="error", passed=not unknown, observed=f"{len(unknown)} unknown",
             expected="all ingredient_id in ingredients")

    # ---- dbt marts --------------------------------------------------------
    dim = models.get("dim_menu_economics", pd.DataFrame())
    vel = models.get("fct_hourly_sales_velocity", pd.DataFrame())
    dep = models.get("fct_inventory_depletion", pd.DataFrame())
    _add(results, name="dim_unique", table="dim_menu_economics", check="uniqueness", severity="error",
         passed=_columns(dim, ["item_id"]) and not dim["item_id"].duplicated().any(),
         observed=len(dim), expected="unique item_id")
    _add(results, name="dim_margin_positive", table="dim_menu_economics", check="business_rule", severity="warn",
         passed=_columns(dim, ["contribution_margin"]) and bool((dim["contribution_margin"] > 0).all()),
         observed=len(dim), expected="all contribution_margin > 0")
    _add(results, name="velocity_nonnegative", table="fct_hourly_sales_velocity", check="accepted_values",
         severity="error", passed=_columns(vel, ["units_sold", "net_revenue"]) and
         bool(((vel["units_sold"] >= 0) & (vel["net_revenue"] >= 0)).all()),
         observed=len(vel), expected="units_sold, net_revenue >= 0")
    if _columns(dep, ["hours_of_cover"]):
        cover = pd.to_numeric(dep["hours_of_cover"], errors="coerce").dropna()
        _add(results, name="cover_nonnegative", table="fct_inventory_depletion", check="business_rule",
             severity="warn", passed=bool((cover >= 0).all()), observed=float(cover.min()) if len(cover) else "n/a",
             expected="hours_of_cover >= 0")

    passed = sum(r["status"] == "pass" for r in results)
    failed = sum(r["status"] == "fail" for r in results)
    warnings = sum(r["status"] == "warn" for r in results)
    score = round((passed + 0.5 * warnings) / max(len(results), 1) * 100, 1)
    return {"checks": results, "score": score, "passed": passed, "failed": failed,
            "warnings": warnings, "total": len(results), "checked_at": now_iso(now)}


def now_iso(now: datetime) -> str:
    return now.isoformat(timespec="seconds")
