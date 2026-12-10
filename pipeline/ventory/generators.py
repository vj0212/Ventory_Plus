"""Faker-powered synthetic payload factories for POS transactions and IoT smart-scale telemetry.

The payload shapes here are the Kafka message contracts (see `streaming/schemas.py`)."""
from __future__ import annotations

import uuid
from datetime import datetime

import numpy as np
from faker import Faker

from .catalog import INGREDIENT_BY_ID, STORAGE_TEMP_C, MenuItem

STORE_ID = "VNT-GRIG-001"
CHANNELS = ["dine_in", "dine_in", "dine_in", "takeaway", "delivery"]
PAYMENTS = ["visa", "mastercard", "amex", "apple_pay", "google_pay", "cash"]


class PayloadFactory:
    def __init__(self, seed: int = 7, store_id: str = STORE_ID):
        self.fake = Faker()
        self.fake.seed_instance(seed)
        self.rng = np.random.default_rng(seed)
        self.store_id = store_id
        self.staff = [self.fake.first_name() for _ in range(8)]

    def pos_transaction(self, ts: datetime, lines: list[tuple[MenuItem, float]]) -> dict:
        """lines = [(menu_item, discount_pct)]; one portion per line."""
        nonce = self.rng.bytes(16).hex()
        txn_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{self.store_id}/{ts.isoformat()}/{nonce}"))
        out_lines = []
        for idx, (item, disc) in enumerate(lines):
            net = round(item.price * (1 - disc), 2)
            out_lines.append({
                "line_id": f"{txn_id}-{idx}",
                "item_id": item.id,
                "item_name": item.name,
                "qty": 1,
                "unit_price": item.price,
                "discount_pct": round(disc, 3),
                "net_amount": net,
            })
        return {
            "event_type": "pos.transaction",
            "schema_version": 2,
            "transaction_id": txn_id,
            "store_id": self.store_id,
            "terminal_id": f"POS-{int(self.rng.integers(1, 5)):02d}",
            "server_name": str(self.rng.choice(self.staff)),
            "channel": str(self.rng.choice(CHANNELS)),
            "payment_method": str(self.rng.choice(PAYMENTS)),
            "covers": int(max(1, len(lines) - int(self.rng.integers(0, 2)))),
            "event_ts": ts.isoformat(),
            "lines": out_lines,
            "total_amount": round(sum(line["net_amount"] for line in out_lines), 2),
        }

    def scale_reading(self, ts: datetime, ingredient_id: str, on_hand_qty: float,
                      temp_offset_c: float = 0.0, battery_pct: float = 100.0) -> dict:
        ing = INGREDIENT_BY_ID[ingredient_id]
        noise = float(self.rng.normal(0, 0.004))  # +-4 g load-cell noise
        weight = max(0.0, on_hand_qty * ing.unit_weight_kg + noise)
        temp = STORAGE_TEMP_C[ing.storage] + temp_offset_c + float(self.rng.normal(0, 0.25))
        return {
            "event_type": "iot.scale.reading",
            "schema_version": 3,
            "device_id": ing.scale_id,
            "store_id": self.store_id,
            "ingredient_id": ing.id,
            "storage_unit": ing.storage,
            "weight_kg": round(weight, 4),
            "temperature_c": round(temp, 2),
            "battery_pct": round(battery_pct, 1),
            "rssi_dbm": int(self.rng.integers(-78, -42)),
            "firmware": "scale-os 2.4.1",
            "event_ts": ts.isoformat(),
        }
