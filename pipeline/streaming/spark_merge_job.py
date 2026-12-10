"""Spark Structured Streaming job: Kafka (POS + IoT) -> Iceberg bronze, and a real-time POS x IoT
merge into silver.

Topology
  readStream(kafka: pos.transactions, iot.scale.readings)
    ├─ bronze.pos_order_lines        (explode order lines, append)
    ├─ bronze.iot_scale_readings     (append)
    └─ foreachBatch -> per-ingredient window: POS theoretical usage ⋈ IoT measured depletion
                    -> MERGE INTO silver.merged_inventory_events  (idempotent on window+ingredient)
                    -> gold.anomalies (shrinkage + cold-chain)

Scope note: this batch job deliberately implements the two *stateless* detectors. The
live FastAPI engine (`pipeline/ventory/anomaly.py`) implements the full set, including
the stateful 4-window rolling residual, 1.5 h cooldown, sensor heartbeat and Prophet-based
demand-spike z-score. Because each foreachBatch call is independent, ``lag()`` only sees
readings inside the current batch: the first reading of a batch has no delta, so its
depletion is not counted. See README "The two runtimes" for the exact split.
"""
from __future__ import annotations

import os

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

from schemas import IOT_SCHEMA, POS_SCHEMA  # noqa: E402  (same directory)

import sys
sys.path.insert(0, "/opt/ventory")
from ventory.catalog import INGREDIENTS, STORAGE_TEMP_C, recipe_rows  # noqa: E402

BOOTSTRAP = os.environ.get("KAFKA_BOOTSTRAP", "kafka:9092")
CHECKPOINT = os.environ.get("CHECKPOINT_DIR", "s3a://warehouse/_checkpoints/merge")
TRIGGER = os.environ.get("TRIGGER_INTERVAL", "10 seconds")
CAT = "lakehouse"


def spark_session() -> SparkSession:
    s3 = os.environ.get("S3_ENDPOINT", "http://minio:9000")
    return (
        SparkSession.builder.appName("ventory-pos-iot-merge")
        .config("spark.sql.extensions", "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
        .config(f"spark.sql.catalog.{CAT}", "org.apache.iceberg.spark.SparkCatalog")
        .config(f"spark.sql.catalog.{CAT}.type", "rest")
        .config(f"spark.sql.catalog.{CAT}.uri", os.environ.get("ICEBERG_REST_URI", "http://iceberg-rest:8181"))
        .config(f"spark.sql.catalog.{CAT}.io-impl", "org.apache.iceberg.aws.s3.S3FileIO")
        .config(f"spark.sql.catalog.{CAT}.warehouse", "s3://warehouse/")
        .config(f"spark.sql.catalog.{CAT}.s3.endpoint", s3)
        .config(f"spark.sql.catalog.{CAT}.s3.path-style-access", "true")
        .config("spark.hadoop.fs.s3a.endpoint", s3)
        .config("spark.hadoop.fs.s3a.path.style.access", "true")
        .config("spark.hadoop.fs.s3a.access.key", os.environ.get("AWS_ACCESS_KEY_ID", "admin"))
        .config("spark.hadoop.fs.s3a.secret.key", os.environ.get("AWS_SECRET_ACCESS_KEY", "password"))
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )


DDL = [
    f"CREATE NAMESPACE IF NOT EXISTS {CAT}.bronze",
    f"CREATE NAMESPACE IF NOT EXISTS {CAT}.silver",
    f"CREATE NAMESPACE IF NOT EXISTS {CAT}.gold",
    f"""CREATE TABLE IF NOT EXISTS {CAT}.bronze.pos_order_lines (
        line_id string, transaction_id string, store_id string, terminal_id string, channel string,
        payment_method string, item_id string, item_name string, qty int, unit_price double,
        discount_pct double, net_amount double, event_ts timestamp, ingested_at timestamp)
        USING iceberg PARTITIONED BY (days(event_ts))
        TBLPROPERTIES ('write.metadata.delete-after-commit.enabled'='true', 'write.metadata.previous-versions-max'='50')""",
    f"""CREATE TABLE IF NOT EXISTS {CAT}.bronze.iot_scale_readings (
        device_id string, store_id string, ingredient_id string, storage_unit string, weight_kg double,
        temperature_c double, battery_pct double, rssi_dbm int, event_ts timestamp, ingested_at timestamp)
        USING iceberg PARTITIONED BY (days(event_ts), ingredient_id)""",
    f"""CREATE TABLE IF NOT EXISTS {CAT}.silver.merged_inventory_events (
        window_start timestamp, window_end timestamp, ingredient_id string, device_id string,
        pos_expected_qty double, iot_measured_qty double, residual_qty double, on_hand_qty double,
        temperature_c double, readings int)
        USING iceberg PARTITIONED BY (days(window_start))""",
    f"""CREATE TABLE IF NOT EXISTS {CAT}.gold.anomalies (
        detected_at timestamp, kind string, severity string, entity string, detail string, value double)
        USING iceberg PARTITIONED BY (days(detected_at))""",
]


def parse(stream: DataFrame) -> tuple[DataFrame, DataFrame]:
    base = stream.select(F.col("topic"), F.col("value").cast("string").alias("json"), F.col("timestamp").alias("kafka_ts"))
    pos = (
        base.filter(F.col("topic") == "pos.transactions")
        .select(F.from_json("json", POS_SCHEMA).alias("p"), "kafka_ts")
        .select("p.*", F.col("kafka_ts").alias("ingested_at"))
        .withColumn("event_ts", F.to_timestamp("event_ts"))
        .withColumn("line", F.explode("lines"))
        .select("line.line_id", "transaction_id", "store_id", "terminal_id", "channel", "payment_method",
                "line.item_id", "line.item_name", F.col("line.qty").cast("int").alias("qty"), "line.unit_price",
                "line.discount_pct", "line.net_amount", "event_ts", "ingested_at")
        .withWatermark("event_ts", "2 minutes")
    )
    iot = (
        base.filter(F.col("topic") == "iot.scale.readings")
        .select(F.from_json("json", IOT_SCHEMA).alias("r"), "kafka_ts")
        .select("r.device_id", "r.store_id", "r.ingredient_id", "r.storage_unit", "r.weight_kg", "r.temperature_c",
                "r.battery_pct", F.col("r.rssi_dbm").cast("int").alias("rssi_dbm"),
                F.to_timestamp("r.event_ts").alias("event_ts"), F.col("kafka_ts").alias("ingested_at"))
        .withWatermark("event_ts", "2 minutes")
    )
    return pos, iot


def merge_batch(spark: SparkSession, recipes: DataFrame, units: DataFrame):
    def _fn(batch: DataFrame, batch_id: int) -> None:
        if batch.rdd.isEmpty():
            return
        pos, iot = parse(batch)
        win = F.window("event_ts", "1 minute")
        expected = (
            pos.join(F.broadcast(recipes), "item_id")
            .groupBy(win.alias("w"), "ingredient_id")
            .agg(F.sum(F.col("qty") * F.col("qty_per_portion")).alias("pos_expected_qty"))
        )
        w = Window.partitionBy("ingredient_id").orderBy("event_ts")
        measured = (
            iot.join(F.broadcast(units), "ingredient_id")
            .withColumn("qty_on_hand", F.col("weight_kg") / F.col("unit_weight_kg"))
            # Batch-local lag: the first reading of each micro-batch has no prior value.
            .withColumn("delta", F.lag("qty_on_hand").over(w) - F.col("qty_on_hand"))
            .groupBy(win.alias("w"), "ingredient_id", "device_id")
            .agg(F.sum(F.greatest(F.col("delta"), F.lit(0.0))).alias("iot_measured_qty"),
                 F.min("qty_on_hand").alias("on_hand_qty"), F.max("temperature_c").alias("temperature_c"),
                 F.count("*").cast("int").alias("readings"))
        )
        merged = (
            measured.join(expected, ["w", "ingredient_id"], "full_outer")
            .select(F.col("w.start").alias("window_start"), F.col("w.end").alias("window_end"), "ingredient_id",
                    "device_id", F.coalesce("pos_expected_qty", F.lit(0.0)).alias("pos_expected_qty"),
                    F.coalesce("iot_measured_qty", F.lit(0.0)).alias("iot_measured_qty"), "on_hand_qty", "temperature_c",
                    F.coalesce("readings", F.lit(0)).alias("readings"))
            .withColumn("residual_qty", F.col("iot_measured_qty") - F.col("pos_expected_qty"))
        )
        merged.createOrReplaceTempView("merged_batch")
        spark.sql(f"""
            MERGE INTO {CAT}.silver.merged_inventory_events t
            USING merged_batch s
            ON t.window_start = s.window_start AND t.ingredient_id = s.ingredient_id
            WHEN MATCHED THEN UPDATE SET *
            WHEN NOT MATCHED THEN INSERT *""")
        # Streaming anomaly rules (mirrors ventory.anomaly.StreamAnomalyDetector)
        limits = {i.id: (max(0.25 if i.unit != "pcs" else 6.0, 0.12 * i.par_level), STORAGE_TEMP_C[i.storage] + 2.4, i.storage)
                  for i in INGREDIENTS}
        rows = []
        for r in merged.collect():
            thr, tmax, storage = limits[r["ingredient_id"]]
            if r["residual_qty"] is not None and r["residual_qty"] > thr:
                rows.append((r["window_end"], "SHRINKAGE", "critical", r["ingredient_id"],
                             f"{r['device_id']} measured {r['residual_qty']:.2f} more depletion than POS explains", float(r["residual_qty"])))
            if storage != "dry" and r["temperature_c"] is not None and r["temperature_c"] > tmax:
                rows.append((r["window_end"], "COLD_CHAIN_BREACH", "critical", storage,
                             f"{r['device_id']} at {r['temperature_c']:.1f}C (limit {tmax:.1f}C)", float(r["temperature_c"])))
        if rows:
            spark.createDataFrame(rows, "detected_at timestamp, kind string, severity string, entity string, detail string, value double") \
                .writeTo(f"{CAT}.gold.anomalies").append()
        print(f"[batch {batch_id}] merged={merged.count()} anomalies={len(rows)}")
    return _fn


def main() -> None:
    spark = spark_session()
    spark.sparkContext.setLogLevel("WARN")
    for stmt in DDL:
        spark.sql(stmt)
    recipes = spark.createDataFrame(recipe_rows())
    units = spark.createDataFrame([{"ingredient_id": i.id, "unit_weight_kg": i.unit_weight_kg} for i in INGREDIENTS])
    raw = (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", BOOTSTRAP)
        .option("subscribe", "pos.transactions,iot.scale.readings")
        .option("startingOffsets", "earliest")
        .option("maxOffsetsPerTrigger", 50_000)
        .load()
    )
    pos, iot = parse(raw)
    q1 = (pos.writeStream.format("iceberg").outputMode("append").trigger(processingTime=TRIGGER)
          .option("checkpointLocation", f"{CHECKPOINT}/bronze_pos").toTable(f"{CAT}.bronze.pos_order_lines"))
    q2 = (iot.writeStream.format("iceberg").outputMode("append").trigger(processingTime=TRIGGER)
          .option("checkpointLocation", f"{CHECKPOINT}/bronze_iot").toTable(f"{CAT}.bronze.iot_scale_readings"))
    q3 = (raw.writeStream.foreachBatch(merge_batch(spark, recipes, units)).trigger(processingTime=TRIGGER)
          .option("checkpointLocation", f"{CHECKPOINT}/silver_merge").start())
    for q in (q1, q2, q3):
        print(f"started query {q.id}")
    spark.streams.awaitAnyTermination()


if __name__ == "__main__":
    main()
