"""Bounded shadow diagnostic journal."""
from collections import deque
import json

class Journal:
    def __init__(self, days=14, max_bytes=50_000_000, max_records=100_000):
        self.age = days * 86400
        self.max_bytes = max_bytes
        self.max_records = max_records
        self.rows = deque()
        self.size = 0

    def append(self, row):
        size = len(json.dumps(row, ensure_ascii=True).encode()) + 2
        self.rows.append((row, size))
        self.size += size
        self.prune(row["at"])

    def prune(self, now):
        while self.rows and (self.rows[0][0]["at"] < now - self.age
                             or self.size > self.max_bytes
                             or len(self.rows) > self.max_records):
            _, size = self.rows.popleft()
            self.size -= size

    def export(self, now):
        self.prune(now)
        return {"records": [row for row, _ in self.rows]}

    def restore(self, data, now):
        for row in (data or {}).get("records", []):
            if isinstance(row, dict) and isinstance(row.get("at"), (int, float)):
                self.append(row)
        self.prune(now)
