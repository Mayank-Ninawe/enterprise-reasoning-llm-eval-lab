from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any


def canonicalize(value: Any) -> bytes:
    def default(item: Any) -> str:
        if isinstance(item, (Decimal, date, datetime)):
            return item.isoformat()
        if hasattr(item, "model_dump"):
            return item.model_dump(mode="json")
        raise TypeError(f"Cannot canonicalize {type(item).__name__}")

    text = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        default=default,
    )
    return text.encode("utf-8")


def snapshot_hash(value: Any) -> str:
    return hashlib.sha256(canonicalize(value)).hexdigest()
