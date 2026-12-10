"""JSON-Schema data contracts for the Kafka topics.

The producer/engine validate a sample of every micro-batch against these contracts before
the payload is treated as trusted. The same files can be published to a Schema Registry or
used by CI; they are deliberately plain Draft 2020-12 JSON Schema, not code.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

CONTRACTS_DIR = Path(__file__).resolve().parents[1] / "contracts"
CONTRACT_FILES = {
    "pos_transaction": "pos_transaction.schema.json",
    "iot_scale_reading": "iot_scale_reading.schema.json",
}


@lru_cache(maxsize=8)
def _validator(kind: str) -> Draft202012Validator:
    if kind not in CONTRACT_FILES:
        raise KeyError(f"unknown contract {kind!r}; expected one of {sorted(CONTRACT_FILES)}")
    schema = json.loads((CONTRACTS_DIR / CONTRACT_FILES[kind]).read_text())
    return Draft202012Validator(schema)


def validate_payload(kind: str, payload: dict) -> list[str]:
    """Return human-readable violations; an empty list means the contract is satisfied."""
    return [
        f"{'/'.join(str(p) for p in error.absolute_path) or '$'}: {error.message}"
        for error in sorted(_validator(kind).iter_errors(payload), key=lambda e: list(e.absolute_path))
    ]


def contract_summary() -> list[dict]:
    """Metadata for the catalog/UI: contract name, version and required fields."""
    out = []
    for kind, filename in CONTRACT_FILES.items():
        schema = json.loads((CONTRACTS_DIR / filename).read_text())
        out.append({
            "name": kind,
            "file": f"pipeline/contracts/{filename}",
            "version": schema.get("properties", {}).get("schema_version", {}).get("const"),
            "required": schema.get("required", []),
        })
    return out
