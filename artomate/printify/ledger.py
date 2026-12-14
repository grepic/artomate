"""Small JSON ledger that remembers which design became which product.

It makes product creation idempotent: the same image for the same catalog
product is created once. Live and dry-run runs use separate files so a dry
run never blocks the real thing.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


class Ledger:
    def __init__(self, path: Path | str):
        self.path = Path(path)

    def _load(self) -> dict:
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def get(self, key: str) -> Optional[dict]:
        return self._load().get(key)

    def find_product(self, product_id: str) -> Optional[tuple[str, dict]]:
        for key, entry in self._load().items():
            if entry.get("product_id") == product_id:
                return key, entry
        return None

    def put(self, key: str, **fields) -> dict:
        data = self._load()
        entry = data.get(key, {})
        entry.update(fields)
        entry["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        entry.setdefault("created_at", entry["updated_at"])
        data[key] = entry
        self._save(data)
        return entry

    def all(self) -> dict:
        return self._load()
