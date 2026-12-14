from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import (
    DEFAULT_LOCKS,
    DEFAULT_MU_MAX_BYTES,
    OPEN_STATUSES,
    TERMINAL,
    ProgressStore,
    SpineError,
    UsageError,
    atomic_write_json,
    is_locked,
    load_progress,
    now_iso,
    set_lock,
    today,
    validate_data,
)


def cmd_init(args) -> int:
    root = Path(args.dir).resolve()
    (root / "tasks" / "promotions").mkdir(parents=True, exist_ok=True)
    (root / "docs").mkdir(parents=True, exist_ok=True)

    claude_md = root / "CLAUDE.md"
    if not claude_md.exists():
        claude_md.write_text(
            "# CLAUDE.md — Agent Governance Rules (OS-Locked by SpineLock)\n\n"
            "1. Read `spinelock path` before starting any task.\n"
            "2. Never edit locked rule files or `docs/roadmap.md` directly.\n"
            "3. Park unplanned findings in `tasks/current.discoveries.md` via `spinelock discover`.\n"
            "4. Closing any scope with `pass` requires `--evidence`; non-root scopes require `--serves`.\n",
            encoding="utf-8",
        )
    agents_md = root / "AGENTS.md"
    if not agents_md.exists():
        agents_md.symlink_to("CLAUDE.md")

    roadmap = root / "docs" / "roadmap.md"
    if not roadmap.exists():
        roadmap.write_text("# Product Roadmap (Promotion-Gated)\n\n## This Week\n- [ ] Initial milestone\n", encoding="utf-8")

    arch = root / "docs" / "architecture.md"
    if not arch.exists():
        arch.write_text("# Architecture SSOT\n\nAuthoritative design invariants live here.\n", encoding="utf-8")

    prog = root / "tasks" / "current.progress.json"
    if not prog.exists():
        atomic_write_json(
            prog,
            {
                "version": 2,
                "task": "tasks/current.md",
                "updated": today(),
                "mu_max_bytes": DEFAULT_MU_MAX_BYTES,
                "items": [],
            },
        )
    print(f"Initialized SpineLock workspace at {root}")
    return 0


def cmd_open(args) -> int:
    path = Path(args.file)
    with ProgressStore(path) as data:
        ids = {i["id"]: i for i in data["items"]}
        if args.id in ids:
            raise SpineError(f"Duplicate scope id: {args.id}")
        if args.parent != "root":
            if args.parent not in ids:
                raise SpineError(f"Parent does not exist: {args.parent}")
            if ids[args.parent]["status"] in TERMINAL:
                raise SpineError(f"Parent {args.parent} is already closed")
        data["items"].append(
            {
                "id": args.id,
                "parent": args.parent,
                "cond": args.cond,
                "status": "in_progress",
                "opened_at": now_iso(),
                "closed_at": None,
                "evidence": "",
                "note": "",
                "serves": "",
            }
        )
        errs = validate_data(data)
        if errs:
            raise SpineError("; ".join(errs))
    print(f"OPEN   {args.id} (parent={args.parent})")
    return 0


def cmd_close(args) -> int:
    path = Path(args.file)
    with ProgressStore(path) as data:
        ids = {i["id"]: i for i in data["items"]}
        if args.id not in ids:
            raise SpineError(f"Scope not found: {args.id}")
        item = ids[args.id]
        if item["status"] in TERMINAL:
            raise SpineError(f"Scope {args.id} already closed ({item['status']})")
        if args.evidence:
            item["evidence"] = args.evidence
        if args.note:
            item["note"] = args.note
        if args.serves:
            item["serves"] = args.serves
        item["status"] = args.status
        item["closed_at"] = now_iso()
        errs = validate_data(data)
        if errs:
            raise SpineError("; ".join(errs))
    print(f"CLOSE  {args.id} -> {args.status}")
    return 0


def cmd_path(args) -> int:
    data = load_progress(Path(args.file))
    errs = validate_data(data)
    if errs:
        raise SpineError("; ".join(errs))
    active = [i for i in data["items"] if i["status"] in OPEN_STATUSES]
    closed = [i for i in data["items"] if i["status"] in TERMINAL]
    print(f"# spine path — {data['task']} (updated {data['updated']})")
    print("\n## ACTIVE PATH")
    for i in active:
        print(f"  [{i['status']}] {i['parent']} -> {i['id']}: {i['cond']}")
    print("\n## CLOSED")
    for i in closed:
        summary = (i.get("evidence") or i.get("note") or "")[:100]
        print(f"  {i['id']} [{i['status']}] {summary}")
    return 0


def cmd_lock(args) -> int:
    root = Path(args.dir).resolve()
    audit = root / "tasks" / "plan-changes.log"
    targets = [root / f for f in (args.files or DEFAULT_LOCKS)]
    for t in targets:
        if not t.exists():
            raise UsageError(f"Missing file: {t}")
        if args.action == "status":
            print(f"{'LOCKED' if is_locked(t) else 'UNLOCKED':9s} {t.relative_to(root)}")
        elif args.action == "lock":
            if not is_locked(t):
                set_lock(t, True, audit)
            print(f"LOCKED    {t.relative_to(root)}")
        elif args.action == "unlock":
            if not args.reason:
                raise UsageError("unlock requires --reason")
            if is_locked(t):
                set_lock(t, False, audit, args.reason)
            print(f"UNLOCKED  {t.relative_to(root)}")
    return 0


def cmd_validate(args) -> int:
    data = load_progress(Path(args.file))
    errs = validate_data(data)
    if errs:
        raise SpineError("; ".join(errs))
    print(f"OK ({len(data['items'])} scopes valid)")
    return 0


def cmd_discover(args) -> int:
    prog = Path(args.file)
    disc = prog.parent / f"{prog.stem.replace('.progress', '')}.discoveries.md"
    disc.parent.mkdir(parents=True, exist_ok=True)
    with open(disc, "a", encoding="utf-8") as fh:
        fh.write(f"- [{now_iso()}] {args.text.strip()}\n")
    print(f"PARKED discovery in {disc}")
    return 0


def cmd_ui(args) -> int:
    from .ui import run_cockpit

    root = Path(args.dir).resolve()
    prog = Path(args.file)
    if not prog.is_absolute():
        prog = root / prog
    return run_cockpit(root=root, progress_file=prog, port=args.port, open_browser=not args.no_browser)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="spinelock", description="OS-level governance for coding agents")
    sub = p.add_subparsers(dest="cmd", required=True)

    s_init = sub.add_parser("init")
    s_init.add_argument("--dir", default=".")
    s_init.set_defaults(func=cmd_init)

    s_open = sub.add_parser("open")
    s_open.add_argument("file")
    s_open.add_argument("parent")
    s_open.add_argument("id")
    s_open.add_argument("cond")
    s_open.set_defaults(func=cmd_open)

    s_close = sub.add_parser("close")
    s_close.add_argument("file")
    s_close.add_argument("id")
    s_close.add_argument("--status", required=True, choices=TERMINAL)
    s_close.add_argument("--evidence")
    s_close.add_argument("--note")
    s_close.add_argument("--serves")
    s_close.set_defaults(func=cmd_close)

    s_path = sub.add_parser("path")
    s_path.add_argument("file")
    s_path.set_defaults(func=cmd_path)

    s_lock = sub.add_parser("guard")
    s_lock.add_argument("action", choices=("status", "lock", "unlock"))
    s_lock.add_argument("files", nargs="*")
    s_lock.add_argument("--dir", default=".")
    s_lock.add_argument("--reason", default="")
    s_lock.set_defaults(func=cmd_lock)

    s_val = sub.add_parser("validate")
    s_val.add_argument("file")
    s_val.set_defaults(func=cmd_validate)

    s_disc = sub.add_parser("discover")
    s_disc.add_argument("file")
    s_disc.add_argument("text")
    s_disc.set_defaults(func=cmd_discover)

    s_ui = sub.add_parser("ui")
    s_ui.add_argument("--dir", default=".")
    s_ui.add_argument("--file", default="tasks/current.progress.json")
    s_ui.add_argument("--port", type=int, default=8765)
    s_ui.add_argument("--no-browser", action="store_true")
    s_ui.set_defaults(func=cmd_ui)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except SpineError as exc:
        print(f"spinelock: REJECTED: {exc}", file=sys.stderr)
        return 1
    except UsageError as exc:
        print(f"spinelock: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
