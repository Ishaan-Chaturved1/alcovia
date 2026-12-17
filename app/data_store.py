from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_SEED_DIR = Path(__file__).resolve().parent.parent / "data_seed"


class DataStore:
    """Thread-safe JSON & JSONL persistence layer with atomic writes and reset support."""

    def __init__(
        self,
        data_dir: Path | None = None,
        seed_dir: Path | None = None,
    ) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else DEFAULT_DATA_DIR
        self.seed_dir = Path(seed_dir) if seed_dir is not None else DEFAULT_SEED_DIR
        self._lock = threading.RLock()

        # In-memory working copies loaded at startup / reset
        self.students: list[dict[str, Any]] = []
        self.parents: list[dict[str, Any]] = []
        self.coaches: list[dict[str, Any]] = []
        self.roadmaps: list[dict[str, Any]] = []
        self.sessions: list[dict[str, Any]] = []
        self.progress_logs: list[dict[str, Any]] = []
        self.faqs: list[dict[str, Any]] = []
        self.meta: dict[str, Any] = {}

        self.load()

    @property
    def actions_log_path(self) -> Path:
        return self.data_dir / "actions_log.jsonl"

    def transaction(self) -> threading.RLock:
        """Return the reentrant lock for atomic read-check-write operations."""
        return self._lock

    def _read_json(self, filename: str) -> Any:
        path = self.data_dir / filename
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _atomic_write_json(self, filename: str, payload: Any) -> None:
        target = self.data_dir / filename
        self.data_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(
            dir=str(self.data_dir), prefix=f".{filename}.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, target)
        except Exception:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

    @staticmethod
    def _deduplicate_sessions(raw_sessions: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Deduplicate exact/repeated session_id entries (e.g., S057 in sessions.json)."""
        seen: set[str] = set()
        deduped: list[dict[str, Any]] = []
        for entry in raw_sessions:
            sid = str(entry.get("session_id", "")).strip()
            if sid and sid in seen:
                continue
            if sid:
                seen.add(sid)
            deduped.append(entry)
        return deduped

    def load(self) -> None:
        with self._lock:
            self.students = self._read_json("students.json")
            self.parents = self._read_json("parents.json")
            self.coaches = self._read_json("coaches.json")
            self.roadmaps = self._read_json("roadmaps.json")
            self.sessions = self._deduplicate_sessions(self._read_json("sessions.json"))
            self.progress_logs = self._read_json("progress_logs.json")
            self.faqs = self._read_json("faqs.json")
            self.meta = self._read_json("meta.json")
            if not self.actions_log_path.exists():
                self.actions_log_path.touch()

    def get_now(self) -> datetime:
        """Return the authoritative current datetime from meta.json (never system clock)."""
        now_str = self.meta.get("now")
        if not now_str:
            raise RuntimeError("meta.json is missing 'now'")
        dt = datetime.fromisoformat(now_str)
        if dt.tzinfo is None:
            tz_name = self.meta.get("timezone", "Asia/Kolkata")
            dt = dt.replace(tzinfo=ZoneInfo(tz_name))
        return dt

    def get_timezone(self) -> ZoneInfo:
        tz_name = self.meta.get("timezone", "Asia/Kolkata")
        return ZoneInfo(tz_name)

    def save_sessions(self) -> None:
        with self._lock:
            self._atomic_write_json("sessions.json", self.sessions)

    def append_action_log(self, entry: dict[str, Any]) -> None:
        with self._lock:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            line = json.dumps(entry, ensure_ascii=False) + "\n"
            with self.actions_log_path.open("a", encoding="utf-8") as f:
                f.write(line)
                f.flush()
                os.fsync(f.fileno())

    def read_action_logs(self) -> list[dict[str, Any]]:
        with self._lock:
            if not self.actions_log_path.exists():
                return []
            entries: list[dict[str, Any]] = []
            with self.actions_log_path.open("r", encoding="utf-8") as f:
                for line in f:
                    stripped = line.strip()
                    if stripped:
                        entries.append(json.loads(stripped))
            return entries

    def next_action_id(self, prefix: str) -> str:
        """Generate a unique sequential ID for tasks/feedback based on existing log entries."""
        with self._lock:
            logs = self.read_action_logs()
            count = sum(1 for item in logs if str(item.get("id", "")).startswith(prefix))
            return f"{prefix}{count + 1:04d}"

    def reset(self) -> None:
        """Restore original JSON files from seed_dir and clear actions_log.jsonl."""
        with self._lock:
            if not self.seed_dir.exists():
                raise RuntimeError(f"Seed directory not found: {self.seed_dir}")
            for seed_file in self.seed_dir.glob("*.json"):
                target = self.data_dir / seed_file.name
                fd, tmp_path = tempfile.mkstemp(
                    dir=str(self.data_dir), prefix=f".{seed_file.name}.", suffix=".tmp"
                )
                os.close(fd)
                try:
                    shutil.copyfile(seed_file, tmp_path)
                    os.replace(tmp_path, target)
                except Exception:
                    if os.path.exists(tmp_path):
                        os.unlink(tmp_path)
                    raise
            # Clear actions_log.jsonl atomically
            fd, tmp_log = tempfile.mkstemp(
                dir=str(self.data_dir), prefix=".actions_log.", suffix=".tmp"
            )
            os.close(fd)
            os.replace(tmp_log, self.actions_log_path)
            self.load()
