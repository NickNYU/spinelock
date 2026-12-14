from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import platform
import subprocess
import tempfile
from pathlib import Path

TERMINAL = ("pass", "fail", "blocked")
OPEN_STATUSES = ("todo", "in_progress")
DEFAULT_MU_MAX_BYTES = 1200
DEFAULT_LOCKS = ("CLAUDE.md", "docs/roadmap.md", "docs/architecture.md")


class SpineError(Exception):
    pass


class UsageError(Exception):
    pass


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def today() -> str:
    return dt.date.today().isoformat()


def atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".spinelock-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def load_progress(path: Path) -> dict:
    if not path.exists():
        raise UsageError(f"Progress file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != 2 or not isinstance(data.get("items"), list):
        raise UsageError(f"Invalid spine v2 file: {path}")
    return data


def mu_bytes(item: dict) -> int:
    return len((item.get("evidence") or "").encode("utf-8")) + len(
        (item.get("note") or "").encode("utf-8")
    )


def validate_data(data: dict) -> list[str]:
    errs: list[str] = []
    limit = int(data.get("mu_max_bytes", DEFAULT_MU_MAX_BYTES))
    ids: dict[str, dict] = {}
    for item in data["items"]:
        iid = item.get("id")
        if not iid or iid in ids:
            errs.append(f"Invalid or duplicate scope id: {iid}")
            continue
        ids[iid] = item

    for iid, item in ids.items():
        status = item.get("status")
        parent = item.get("parent")
        if status not in OPEN_STATUSES + TERMINAL:
            errs.append(f"{iid}: invalid status {status}")
        if parent != "root" and parent not in ids:
            errs.append(f"{iid}: missing parent {parent}")
        if status == "pass" and not item.get("evidence"):
            errs.append(f"{iid}: status=pass requires --evidence")
        if status in ("fail", "blocked") and not item.get("note"):
            errs.append(f"{iid}: status={status} requires --note")
        if status in TERMINAL and parent != "root" and not item.get("serves"):
            errs.append(f"{iid}: closing non-root scope requires --serves")
        if mu_bytes(item) > limit:
            errs.append(f"{iid}: mu exceeds {limit} bytes ({mu_bytes(item)} B)")
        if status in TERMINAL:
            open_kids = [
                c["id"]
                for c in data["items"]
                if c.get("parent") == iid and c.get("status") not in TERMINAL
            ]
            if open_kids:
                errs.append(f"{iid}: open child scopes must close first: {', '.join(open_kids)}")
    return errs


class ProgressStore:
    def __init__(self, path: Path):
        self.path = path
        self.lock_path = Path(str(path) + ".lock")
        self.fh = None

    def __enter__(self) -> dict:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = open(self.lock_path, "a+", encoding="utf-8")
        fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX)
        self.data = load_progress(self.path)
        return self.data

    def __exit__(self, exc_type, exc, tb) -> None:
        if exc_type is None:
            self.data["updated"] = today()
            atomic_write_json(self.path, self.data)
        fcntl.flock(self.fh.fileno(), fcntl.LOCK_UN)
        self.fh.close()


def is_locked(path: Path) -> bool:
    if not path.exists():
        return False
    if platform.system() == "Darwin":
        out = subprocess.check_output(["stat", "-f", "%Sf", str(path)], text=True)
        return "uchg" in out.split(",") or "uchg" in out.split()
    return False


def set_lock(path: Path, lock: bool, audit_log: Path, reason: str = "") -> None:
    if platform.system() == "Darwin":
        flag = "uchg" if lock else "nouchg"
        subprocess.run(["chflags", flag, str(path)], check=True)
    audit_log.parent.mkdir(parents=True, exist_ok=True)
    action = "LOCK" if lock else "UNLOCK"
    line = f'{now_iso()} {action} {path} reason="{reason}"\n' if reason else f"{now_iso()} {action} {path}\n"
    with open(audit_log, "a", encoding="utf-8") as fh:
        fh.write(line)
