"""Kafka message contracts as Spark StructTypes (must match ventory/generators.py)."""
from pyspark.sql.types import ArrayType, DoubleType, IntegerType, StringType, StructField, StructType

POS_LINE = StructType([
    StructField("line_id", StringType()), StructField("item_id", StringType()), StructField("item_name", StringType()),
    StructField("qty", IntegerType()), StructField("unit_price", DoubleType()), StructField("discount_pct", DoubleType()),
    StructField("net_amount", DoubleType()),
])

POS_SCHEMA = StructType([
    StructField("event_type", StringType()), StructField("schema_version", IntegerType()),
    StructField("transaction_id", StringType()), StructField("store_id", StringType()),
    StructField("terminal_id", StringType()), StructField("server_name", StringType()),
    StructField("channel", StringType()), StructField("payment_method", StringType()),
    StructField("covers", IntegerType()), StructField("event_ts", StringType()),
    StructField("lines", ArrayType(POS_LINE)), StructField("total_amount", DoubleType()),
])

IOT_SCHEMA = StructType([
    StructField("event_type", StringType()), StructField("schema_version", IntegerType()),
    StructField("device_id", StringType()), StructField("store_id", StringType()),
    StructField("ingredient_id", StringType()), StructField("storage_unit", StringType()),
    StructField("weight_kg", DoubleType()), StructField("temperature_c", DoubleType()),
    StructField("battery_pct", DoubleType()), StructField("rssi_dbm", IntegerType()),
    StructField("firmware", StringType()), StructField("event_ts", StringType()),
])
