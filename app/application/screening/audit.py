"""Append-only audit trail (JSON Lines). One event per line."""
import json
import threading
from datetime import datetime, timezone
from pathlib import Path


class AuditLog:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def log(self, event_type: str, case_id: str, details: dict):
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event_type,
            "case_id": case_id,
            **details,
        }
        with self._lock, open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")

    def read_case(self, case_id: str):
        """All events for one case, oldest first."""
        if not self.path.exists():
            return []
        with open(self.path, encoding="utf-8") as f:
            events = [json.loads(line) for line in f if line.strip()]
        return [e for e in events if e["case_id"] == case_id]
