"""Store approved invoices in a local JSON file."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from .parser import Invoice

_AMOUNTS = ("subtotal", "vat", "total")


def _to_json(inv: Invoice) -> dict[str, Any]:
    data = dict(vars(inv))
    data["date"] = inv.date.isoformat() if inv.date else None
    data["cvr"] = list(inv.cvr)
    data["accounts"] = sorted(inv.accounts)
    for name in _AMOUNTS:
        data[name] = None if data[name] is None else str(data[name])
    return data


def _from_json(data: dict[str, Any]) -> Invoice:
    data = dict(data)
    data["date"] = date.fromisoformat(data["date"]) if data["date"] else None
    data["cvr"] = tuple(data["cvr"])
    data["accounts"] = frozenset(data["accounts"])
    for name in _AMOUNTS:
        data[name] = None if data[name] is None else Decimal(data[name])
    return Invoice(**data)


def load(path: Path) -> list[Invoice]:
    if not path.exists():
        return []
    return [_from_json(d) for d in json.loads(path.read_text(encoding="utf-8"))]


def save(path: Path, invoices: Iterable[Invoice]) -> None:
    # Write to a temporary file first, so an interruption cannot corrupt the history.
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps([_to_json(i) for i in invoices], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    os.replace(temporary, path)
