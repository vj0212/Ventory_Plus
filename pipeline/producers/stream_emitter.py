"""Continuously emit Faker-generated POS transactions and IoT smart-scale telemetry to Kafka.

Both streams come from one kitchen digital twin so weights and sales stay physically consistent
(each scale's weight drop must match recipe usage, unless an anomaly is injected).

    python -m producers.stream_emitter --bootstrap localhost:29092 --speed 10
    python -m producers.stream_emitter --only pos      # POS only
    python -m producers.stream_emitter --only iot      # IoT only
    python -m producers.stream_emitter --dry-run       # print JSON to stdout, no Kafka
"""
from __future__ import annotations

import argparse
import json
import signal
import sys
import time
from datetime import datetime, timedelta, timezone

import numpy as np

from ventory.catalog import INGREDIENTS, MENU_BY_ID
from ventory.generators import PayloadFactory
from ventory.simulator import DemandModel, Kitchen

POS_TOPIC = "pos.transactions"
IOT_TOPIC = "iot.scale.readings"
DECISIONS_TOPIC = "ventory.decisions"


class Sink:
    def __init__(self, bootstrap: str | None):
        self.producer = None
        if bootstrap:
            from confluent_kafka import Producer

            self.producer = Producer({"bootstrap.servers": bootstrap, "linger.ms": 20, "compression.type": "zstd",
                                      "enable.idempotence": True, "acks": "all"})

    def send(self, topic: str, key: str, payload: dict) -> None:
        data = json.dumps(payload, separators=(",", ":")).encode()
        if self.producer is None:
            sys.stdout.write(f"{topic} {data.decode()}\n")
            return
        self.producer.produce(topic, key=key.encode(), value=data)
        self.producer.poll(0)

    def flush(self) -> None:
        if self.producer is not None:
            self.producer.flush(5)


def run(args: argparse.Namespace) -> None:
    rng = np.random.default_rng(args.seed)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    kitchen, demand, factory = Kitchen(now, rng), DemandModel(rng), PayloadFactory(args.seed)
    sink = Sink(None if args.dry_run else args.bootstrap)
    offline: dict[str, int] = {}
    stop = {"flag": False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(flag=True))
    ticks = 0
    while not stop["flag"] and (args.max_ticks == 0 or ticks < args.max_ticks):
        ticks += 1
        minutes = args.tick_seconds / 60.0 * args.speed
        now += timedelta(minutes=minutes)
        kitchen.step_logistics(now)
        if args.only in (None, "pos"):
            for _ in range(demand.sample_order_count(now, minutes)):
                lines = [(MENU_BY_ID[i], 0.0) for i in demand.sample_basket() if kitchen.sell(MENU_BY_ID[i], 0.0)]
                if lines:
                    p = factory.pos_transaction(now, lines)
                    sink.send(POS_TOPIC, p["transaction_id"], p)
        # chaos monkey: occasional real-world anomalies so the detectors have something to catch
        if args.chaos and rng.random() < 0.01:
            ing = INGREDIENTS[int(rng.integers(0, len(INGREDIENTS)))]
            kitchen.shrink(ing.id, ing.par_level * 0.15)
        if args.chaos and rng.random() < 0.005:
            offline[INGREDIENTS[int(rng.integers(0, len(INGREDIENTS)))].scale_id] = 6
        if args.only in (None, "iot"):
            for ing in INGREDIENTS:
                if offline.get(ing.scale_id, 0) > 0:
                    offline[ing.scale_id] -= 1
                    continue
                r = factory.scale_reading(now, ing.id, kitchen.on_hand(ing.id))
                sink.send(IOT_TOPIC, r["device_id"], r)
        sink.flush() if ticks % 10 == 0 else None
        if not args.dry_run:
            time.sleep(args.tick_seconds)
    sink.flush()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bootstrap", default="localhost:29092")
    ap.add_argument("--speed", type=float, default=10.0, help="simulated minutes per real minute multiplier")
    ap.add_argument("--tick-seconds", type=float, default=1.0)
    ap.add_argument("--only", choices=["pos", "iot"], default=None)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--chaos", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-ticks", type=int, default=0)
    run(ap.parse_args())


if __name__ == "__main__":
    main()
