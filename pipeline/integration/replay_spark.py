"""Exercise the real foreachBatch writer with local Spark and a filesystem Iceberg catalog."""
import json
import sys
import tempfile
from pathlib import Path

from pyspark.sql import SparkSession

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "streaming")]
from spark_merge_job import DDL, merge_batch
from ventory.catalog import INGREDIENTS, recipe_rows


def run(spark):
    for stmt in DDL:
        spark.sql(stmt)
    writer = merge_batch(spark, spark.createDataFrame(recipe_rows()), spark.createDataFrame(
        [{"ingredient_id": i.id, "unit_weight_kg": float(i.unit_weight_kg)} for i in INGREDIENTS]))
    def batch(batch_id, minute, weight, temperature):
        ts = f"2026-03-02T12:{minute}:00"
        reading = dict(event_ts=ts, device_id="scale-1", ingredient_id="beef", weight_kg=weight,
                       store_id="demo", temperature_c=temperature)
        frame = spark.createDataFrame([("iot.scale.readings", json.dumps(reading), ts)],
                                      ["topic", "value", "timestamp"]).selectExpr(
            "topic", "value", "cast(timestamp as timestamp) as timestamp")
        writer(frame, batch_id)

    batch(0, "00", 12.0, 3.0)
    batch(1, "02", 5.0, 10.0)
    batch(2, "01", 6.0, 3.0)
    batch(2, "01", 6.0, 3.0)
    rows = spark.sql("select iot_measured_qty from lakehouse.silver.merged_inventory_events "
                     "order by window_start").collect()
    assert [r[0] for r in rows] == [0, 6, 1], rows
    assert spark.table("lakehouse.bronze.iot_scale_readings").count() == 3
    assert spark.table("lakehouse.gold.anomalies").count() == 2


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as warehouse:
        spark = (SparkSession.builder.master("local[2]").appName("ventory-replay-test")
                 .config("spark.sql.shuffle.partitions", 2)
                 .config("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
                 .config("spark.sql.catalog.lakehouse", "org.apache.iceberg.spark.SparkCatalog")
                 .config("spark.sql.catalog.lakehouse.type", "hadoop")
                 .config("spark.sql.catalog.lakehouse.warehouse", Path(warehouse).as_uri()).getOrCreate())
        spark.sparkContext.setLogLevel("ERROR")
        try:
            run(spark)
            print("PASS: duplicates, late telemetry, cross-batch depletion and alert correction")
        finally:
            spark.stop()
