"""Case storage. JSON file for the demo; swap for a database in production."""
import copy
import json
import os
import threading
from pathlib import Path


class CaseStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()  # callers use it for read-modify-write
        self._cases = {}
        if self.path.exists():
            self._cases = json.loads(self.path.read_text(encoding="utf-8") or "{}")

    def _flush(self):
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._cases, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)  # atomic swap

    def save(self, case: dict):
        with self.lock:
            self._cases[case["case_id"]] = copy.deepcopy(case)
            self._flush()

    def get(self, case_id: str):
        with self.lock:
            case = self._cases.get(case_id)
            return copy.deepcopy(case) if case else None

    def get_by_payment(self, payment_id: str):
        with self.lock:
            for case in self._cases.values():
                if case["payment"]["payment_id"] == payment_id:
                    return copy.deepcopy(case)
        return None

    def list(self, status=None):
        with self.lock:
            cases = [c for c in self._cases.values() if status is None or c["status"] == status]
            return copy.deepcopy(sorted(cases, key=lambda c: c["created_at"]))
