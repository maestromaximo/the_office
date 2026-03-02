from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import threading
from typing import Any


@dataclass(frozen=True)
class UniqueEntryRecord:
    signal: str
    fingerprint: str
    name: str | None
    body: str | None
    attribute_keys: list[str]
    sample_attributes: dict[str, Any]
    first_seen_at: str
    last_seen_at: str
    count: int


class OTelDebugRecorder:
    def __init__(self, root: Path) -> None:
        self._lock = threading.Lock()
        self._dir = root / "debug" / "otel"
        self._requests_path = self._dir / "requests.jsonl"
        self._unique_path = self._dir / "unique_entries.json"
        self._dir.mkdir(parents=True, exist_ok=True)

    @property
    def requests_path(self) -> Path:
        return self._requests_path

    @property
    def unique_path(self) -> Path:
        return self._unique_path

    def record(
        self,
        *,
        signal: str,
        payload: dict[str, Any],
        parsed_events: list[dict[str, Any]],
        entries: list[dict[str, Any]],
    ) -> None:
        timestamp = datetime.now(timezone.utc).isoformat()
        request_record = {
            "received_at": timestamp,
            "signal": signal,
            "parsed_events": parsed_events,
            "entry_count": len(entries),
            "entries": entries,
            "payload": payload,
        }

        with self._lock:
            with self._requests_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(request_record, sort_keys=True))
                handle.write("\n")

            unique_entries = self._load_unique_entries()
            for entry in entries:
                fingerprint = self._fingerprint(signal, entry)
                current = unique_entries.get(fingerprint)
                if current is None:
                    unique_entries[fingerprint] = asdict(
                        UniqueEntryRecord(
                            signal=signal,
                            fingerprint=fingerprint,
                            name=entry.get("name"),
                            body=entry.get("body"),
                            attribute_keys=sorted(entry.get("attributes", {}).keys()),
                            sample_attributes=entry.get("attributes", {}),
                            first_seen_at=timestamp,
                            last_seen_at=timestamp,
                            count=1,
                        )
                    )
                    continue

                current["last_seen_at"] = timestamp
                current["count"] += 1

            with self._unique_path.open("w", encoding="utf-8") as handle:
                json.dump(unique_entries, handle, indent=2, sort_keys=True)

    def _load_unique_entries(self) -> dict[str, dict[str, Any]]:
        if not self._unique_path.exists():
            return {}
        with self._unique_path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _fingerprint(self, signal: str, entry: dict[str, Any]) -> str:
        fingerprint_payload = {
            "signal": signal,
            "name": entry.get("name"),
            "body": entry.get("body"),
            "attribute_keys": sorted(entry.get("attributes", {}).keys()),
        }
        encoded = json.dumps(fingerprint_payload, sort_keys=True).encode("utf-8")
        return hashlib.sha1(encoded).hexdigest()
