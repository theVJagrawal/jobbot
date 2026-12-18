from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Forget entries after this long so the file stays small.
KEEP_DAYS = 21


def _now() -> datetime:
    return datetime.now(timezone.utc)


class SeenStore:
    """
    Remembers what has already been processed, in a small JSON file.

    ids:  every job uid we've evaluated (sent or rejected), so we never
          re-download its details or email it twice.
    keys: title|company of jobs we've emailed, so reposts with a new id
          are skipped for a few days.

    In GitHub Actions the workflow commits this file back after each run.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.ids: dict[str, str] = {}
        self.keys: dict[str, str] = {}
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8") or "{}")
            self.ids = data.get("ids", {})
            self.keys = data.get("keys", {})

    def has_id(self, uid: str) -> bool:
        return uid in self.ids

    def recent_key(self, key: str, within_days: int) -> bool:
        stamp = self.keys.get(key)
        if not stamp:
            return False
        return _now() - datetime.fromisoformat(stamp) < timedelta(days=within_days)

    def add_id(self, uid: str) -> None:
        self.ids[uid] = _now().isoformat()

    def add_key(self, key: str) -> None:
        self.keys[key] = _now().isoformat()

    def save(self) -> None:
        cutoff = _now() - timedelta(days=KEEP_DAYS)

        def fresh(d: dict[str, str]) -> dict[str, str]:
            return {k: v for k, v in d.items() if datetime.fromisoformat(v) >= cutoff}

        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"ids": fresh(self.ids), "keys": fresh(self.keys)}
        self.path.write_text(json.dumps(payload, indent=1, sort_keys=True), encoding="utf-8")
