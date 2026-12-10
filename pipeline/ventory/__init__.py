"""Ventory core: shared domain, stream generators, forecasting, optimisation and
anomaly logic. Imported by the Kafka producers, the Spark job, the ML service,
the Streamlit app and the live FastAPI engine so every runtime uses one brain."""

__version__ = "1.0.0"
