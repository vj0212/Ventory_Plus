"""Apache Iceberg lakehouse helpers (pyiceberg).

* Docker stack: REST catalog + MinIO (S3FileIO) - see `rest_catalog()`.
* Live / CI mode: SQLite SQL catalog + local warehouse directory - see `local_catalog()`.
Both expose the same bronze/silver tables, so producers, ML and the UI share one contract."""
from __future__ import annotations

import os
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pyarrow as pa

TS = pa.timestamp("us", tz="UTC")
TABLE_PROPS = {"write.metadata.delete-after-commit.enabled": "true", "write.metadata.previous-versions-max": "10"}

SCHEMAS: dict[str, pa.Schema] = {
    "bronze.pos_order_lines": pa.schema([
        ("line_id", pa.string()), ("transaction_id", pa.string()), ("store_id", pa.string()),
        ("terminal_id", pa.string()), ("channel", pa.string()), ("payment_method", pa.string()),
        ("item_id", pa.string()), ("item_name", pa.string()), ("qty", pa.int32()),
        ("unit_price", pa.float64()), ("discount_pct", pa.float64()), ("net_amount", pa.float64()),
        ("event_ts", TS), ("ingested_at", TS),
    ]),
    "bronze.iot_scale_readings": pa.schema([
        ("device_id", pa.string()), ("store_id", pa.string()), ("ingredient_id", pa.string()),
        ("storage_unit", pa.string()), ("weight_kg", pa.float64()), ("temperature_c", pa.float64()),
        ("battery_pct", pa.float64()), ("rssi_dbm", pa.int32()), ("event_ts", TS), ("ingested_at", TS),
    ]),
    "silver.merged_inventory_events": pa.schema([
        ("window_start", TS), ("window_end", TS), ("ingredient_id", pa.string()), ("device_id", pa.string()),
        ("pos_expected_qty", pa.float64()), ("iot_measured_qty", pa.float64()), ("residual_qty", pa.float64()),
        ("on_hand_qty", pa.float64()), ("temperature_c", pa.float64()), ("readings", pa.int32()),
    ]),
    "gold.menu_decisions": pa.schema([
        ("decided_at", TS), ("item_id", pa.string()), ("state", pa.string()), ("discount", pa.float64()),
        ("final_price", pa.float64()), ("spoilage_score", pa.float64()), ("stockout_score", pa.float64()),
        ("priority", pa.float64()), ("reason", pa.string()), ("model_version", pa.int32()),
    ]),
    "gold.stockout_forecasts": pa.schema([
        ("forecast_at", TS), ("ingredient_id", pa.string()), ("on_hand", pa.float64()),
        ("stockout_at", TS), ("hours_to_stockout", pa.float64()), ("spoilage_risk", pa.float64()),
        ("stockout_risk", pa.float64()), ("expected_waste_value", pa.float64()), ("model_version", pa.int32()),
    ]),
}


def local_catalog(warehouse: str | Path):
    from pyiceberg.catalog.sql import SqlCatalog

    path = Path(warehouse).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return SqlCatalog("ventory", uri=f"sqlite:///{path}/catalog.db", warehouse=path.as_posix())


def rest_catalog():
    from pyiceberg.catalog import load_catalog

    return load_catalog("lakehouse", **{
        "type": "rest",
        "uri": os.environ.get("ICEBERG_REST_URI", "http://iceberg-rest:8181"),
        "s3.endpoint": os.environ.get("S3_ENDPOINT", "http://minio:9000"),
        "s3.access-key-id": os.environ.get("AWS_ACCESS_KEY_ID", "admin"),
        "s3.secret-access-key": os.environ.get("AWS_SECRET_ACCESS_KEY", "password"),
        "s3.region": os.environ.get("AWS_REGION", "us-east-1"),
        "s3.path-style-access": "true",
    })


class Lakehouse:
    def __init__(self, catalog, *, tables=None):
        self.names = tuple(SCHEMAS if tables is None else tables)
        self.catalog = catalog
        self._lock = threading.Lock()
        self.tables = {}
        for ns in {n.split(".")[0] for n in self.names}:
            try:
                self.catalog.create_namespace(ns)
            except Exception:  # already exists
                pass
        for name in self.names:
            schema = SCHEMAS[name]
            try:
                table = self.catalog.load_table(name)
            except Exception:
                table = self.catalog.create_table(name, schema=schema, properties=TABLE_PROPS)
            if any(table.properties.get(k) != v for k, v in TABLE_PROPS.items()):
                with table.transaction() as tx:
                    tx.set_properties(**TABLE_PROPS)
                table = self.catalog.load_table(name)
            self.tables[name] = table

    def append(self, name: str, rows: list[dict]) -> int | None:
        if not rows:
            return None
        schema = SCHEMAS[name]
        arrow = pa.Table.from_pylist([{f.name: r.get(f.name) for f in schema} for r in rows], schema=schema)
        with self._lock:
            table = self.tables[name]
            table.append(arrow)
            table = self.tables[name] = self.catalog.load_table(name)
            snap = table.current_snapshot()
            return snap.snapshot_id if snap else None

    def expire_snapshots(self, older_than: datetime) -> int:
        """Snapshot retention for long-running streams (data files stay referenced by the
        current snapshot because the tables are append-only)."""
        expired = 0
        with self._lock:
            for name in self.names:
                t = self.catalog.load_table(name)
                cur = t.current_snapshot()
                old = [sn.snapshot_id for sn in t.metadata.snapshots
                       if cur and sn.snapshot_id != cur.snapshot_id and sn.timestamp_ms < older_than.timestamp() * 1000]
                if old:
                    t.maintenance.expire_snapshots().by_ids(old).commit()
                    expired += len(old)
                self.tables[name] = self.catalog.load_table(name)
        return expired

    def maintenance(self, retention_minutes: int = 30) -> dict:
        """On-demand snapshot retention. PyIceberg 0.12 exposes expiry locally; compaction
        and manifest rewrite are delegated to Spark/Trino maintenance in the Docker stack."""
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=max(1, int(retention_minutes)))
        expired = self.expire_snapshots(cutoff)
        return {"expired_snapshots": expired, "retention_minutes": int(retention_minutes),
                "tables": self.stats()}

    def stats(self) -> list[dict]:
        out = []
        with self._lock:
            for name in self.names:
                t = self.catalog.load_table(name)
                snap = t.current_snapshot()
                summary = snap.summary if snap else None
                get = (lambda k: int(summary.additional_properties.get(k, 0))) if summary else (lambda k: 0)
                out.append({
                    "table": name, "format": "iceberg/parquet", "format_version": t.metadata.format_version,
                    "snapshots": len(t.metadata.snapshots), "current_snapshot_id": snap.snapshot_id if snap else None,
                    "total_records": get("total-records"), "total_data_files": get("total-data-files"),
                    "total_size_bytes": get("total-files-size"),
                    "last_commit": datetime.fromtimestamp(snap.timestamp_ms / 1000, tz=timezone.utc).isoformat() if snap else None,
                })
        return out

    def scan(self, name: str, row_filter: str | None = None) -> pa.Table:
        with self._lock:
            t = self.catalog.load_table(name)
        return t.scan(row_filter=row_filter).to_arrow() if row_filter else t.scan().to_arrow()

    # DuckDB's SQL surface is much wider than "SELECT". Even with external access disabled
    # these are rejected explicitly so the error is obvious instead of a provider stack trace.
    _FORBIDDEN = re.compile(
        r"\b(read_csv|read_csv_auto|read_parquet|parquet_scan|read_json|read_json_auto|json_scan|"
        r"read_text|read_blob|glob|httpfs|install|load|attach|detach|copy|export|pragma|call|"
        r"create|insert|update|delete|drop|alter|truncate|vacuum|analyze|use|set|reset)\b",
        re.I,
    )

    def query(self, sql: str, limit: int = 200) -> dict:
        """Read-only SQL over Iceberg snapshots via DuckDB (tables addressed as bronze_pos_order_lines, ...)."""
        import duckdb

        lowered = sql.strip().lower()
        if not (lowered.startswith("select") or lowered.startswith("with")) or ";" in lowered.rstrip(";"):
            raise ValueError("Only single read-only SELECT/WITH statements are allowed")
        if self._FORBIDDEN.search(lowered):
            raise ValueError("That function or statement is not allowed in the lakehouse console")
        limit = max(1, min(int(limit), 1000))
        # Belt and braces: the allowlist above plus a DuckDB config that cannot touch the
        # host filesystem, extensions or network even if a function slips through.
        con = duckdb.connect(":memory:", config={
            "enable_external_access": "false",
            "allow_unsigned_extensions": "false",
            "autoinstall_known_extensions": "false",
            "autoload_known_extensions": "false",
        })
        try:
            for name in self.names:
                alias = name.replace(".", "_")
                if alias in lowered:
                    con.register(alias, self.scan(name))
            rel = con.execute(f"select * from ({sql.rstrip(';')}) as q limit {int(limit)}")
            cols = [d[0] for d in rel.description]
            rows = [[_jsonable(v) for v in r] for r in rel.fetchall()]
            return {"columns": cols, "rows": rows}
        finally:
            con.close()


def _jsonable(v):
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, float):
        return round(v, 4)
    return v if isinstance(v, (int, str, bool)) or v is None else str(v)
