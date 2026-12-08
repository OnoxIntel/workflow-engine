from __future__ import annotations

import time
from typing import Any

from engine.handlers.registry import register


@register("etl.extract")
def extract(params: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """Simulate extracting records from a source."""
    source = str(params.get("source", "customers.csv"))
    count = int(params.get("count", 3))
    time.sleep(float(params.get("sleep_seconds", 0.2)))
    records = [{"id": i + 1, "value": (i + 1) * 10, "source": source} for i in range(count)]
    return {"source": source, "records": records, "extracted": len(records)}


@register("etl.transform")
def transform(params: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """Simulate transforming records."""
    records = params.get("records")
    if not isinstance(records, list):
        # Allow passing through from upstream via params
        records = [{"id": 1, "value": 10}]
    factor = int(params.get("factor", 2))
    time.sleep(float(params.get("sleep_seconds", 0.2)))
    transformed = []
    for r in records:
        item = dict(r)
        item["value"] = int(item.get("value", 0)) * factor
        transformed.append(item)
    return {"records": transformed, "transformed": len(transformed), "factor": factor}


@register("etl.load")
def load(params: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """Simulate loading records into a destination."""
    destination = str(params.get("destination", "warehouse"))
    records = params.get("records", [])
    count = len(records) if isinstance(records, list) else 0
    time.sleep(float(params.get("sleep_seconds", 0.2)))
    return {"destination": destination, "loaded": count, "status": "ok"}
