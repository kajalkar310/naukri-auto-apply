"""Tracks which jobs we've already applied to, so reruns never double-apply."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "data" / "applied.json"


class ApplicationLog:
    def __init__(self, path: Path = DEFAULT_PATH):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._entries: dict[str, dict] = self._load()

    def _load(self) -> dict[str, dict]:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}

    def _save(self) -> None:
        self.path.write_text(
            json.dumps(self._entries, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def has_applied(self, job_id: str) -> bool:
        return job_id in self._entries

    def record(self, job_id: str, title: str, company: str, status: str = "applied") -> None:
        self._entries[job_id] = {
            "title": title,
            "company": company,
            "status": status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self._save()

    def count(self) -> int:
        return len(self._entries)
