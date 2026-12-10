"""Lightweight in-process executor for the dbt project (live mode).

Renders the subset of Jinja the models use - `{{ ref() }}`, `{{ source() }}`, `{{ config() }}` and
`{% if is_incremental() %}` blocks - then executes the compiled SQL on DuckDB in dependency order.
The *same* .sql files are run by real `dbt build` against Trino/Iceberg in the Docker stack."""
from __future__ import annotations

import re
import time
from pathlib import Path

import pandas as pd

DBT_DIR = Path(__file__).resolve().parents[1] / "dbt" / "ventory_dbt"
MODEL_ORDER = [
    "staging/stg_pos_order_lines", "staging/stg_iot_scale_readings", "staging/stg_merged_inventory_events",
    "marts/dim_menu_economics", "marts/fct_hourly_sales_velocity", "marts/fct_inventory_depletion",
]

_REF = re.compile(r"\{\{\s*ref\(\s*['\"](\w+)['\"]\s*\)\s*\}\}")
_SRC = re.compile(r"\{\{\s*source\(\s*['\"](\w+)['\"]\s*,\s*['\"](\w+)['\"]\s*\)\s*\}\}")
_CFG = re.compile(r"\{\{\s*config\(.*?\)\s*\}\}", re.S)
_INC = re.compile(r"\{%-?\s*if is_incremental\(\)\s*-?%\}.*?\{%-?\s*endif\s*-?%\}", re.S)


def compile_sql(sql: str) -> str:
    sql = _CFG.sub("", sql)
    sql = _INC.sub("", sql)
    sql = _SRC.sub(lambda m: m.group(2), sql)
    return _REF.sub(lambda m: m.group(1), sql).strip()


def load_models() -> list[tuple[str, str]]:
    return [(p.split("/")[-1], compile_sql((DBT_DIR / "models" / f"{p}.sql").read_text())) for p in MODEL_ORDER]


def run_project(sources: dict[str, pd.DataFrame], seeds: dict[str, pd.DataFrame]) -> dict:
    """Returns {'models': {name: DataFrame}, 'runs': [{model, rows, ms}], 'elapsed_ms'}."""
    import duckdb

    t0 = time.perf_counter()
    con = duckdb.connect(":memory:")
    try:
        for name, df in {**sources, **seeds}.items():
            con.register(name, df)
        outputs, runs = {}, []
        for name, sql in load_models():
            t = time.perf_counter()
            con.execute(f"create or replace table {name} as {sql}")
            df = con.execute(f"select * from {name}").df()
            outputs[name] = df
            runs.append({"model": name, "rows": int(len(df)), "ms": round((time.perf_counter() - t) * 1000, 1),
                         "status": "success"})
        return {"models": outputs, "runs": runs, "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)}
    finally:
        con.close()


def seed_frames() -> dict[str, pd.DataFrame]:
    seeds = {}
    for csv in (DBT_DIR / "seeds").glob("*.csv"):
        seeds[csv.stem] = pd.read_csv(csv)
    return seeds
