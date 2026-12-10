"""Shared Mongo handle — import `client`/`db` from here (server.py, routers, seed.py)."""

import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING, IndexModel

load_dotenv(Path(__file__).parent.parent / ".env")

mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ["DB_NAME"]]

logger = logging.getLogger(__name__)

# One entry per collection: every field a route filters, sorts, or dedupes on. Applied by ensure_indexes() at startup.
INDEXES: dict[str, list[IndexModel]] = {
    "anomalies": [IndexModel([("run_id", ASCENDING), ("created_at", DESCENDING)], name="run_created"),
                  IndexModel([("run_id", ASCENDING), ("store_id", ASCENDING), ("created_at", DESCENDING)], name="run_store_created")],
    "email_log": [IndexModel([("created_at", DESCENDING)], name="created_desc"),
                  IndexModel([("kind", ASCENDING), ("status", ASCENDING), ("created_at", DESCENDING)], name="kind_status_created")],
    "model_runs": [IndexModel([("run_id", ASCENDING), ("created_at", DESCENDING)], name="run_created")],
    "store_plans": [IndexModel([("store_id", ASCENDING)], name="store_id", unique=True)],
    "settings": [IndexModel([("key", ASCENDING)], name="key", unique=True)],
}


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:  # one at a time so a bad spec skips only itself
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:  # never block boot on an index; the log line names what to fix
                logger.error("ensure_indexes(%s.%s): %s", collection, model.document["name"], exc)
