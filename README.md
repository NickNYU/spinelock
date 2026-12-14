# SpineLock

**OS-level file locks and scope guardrails for AI coding agents (Claude Code, Cursor, Codex).**

AI coding agents drift. They quietly edit your `CLAUDE.md` or `docs/roadmap.md`, mark parent tasks complete while subtasks are still broken, and pollute your context window with unplanned detours.

**SpineLock** fixes this at the OS and state-machine level—100% local, zero cloud lock-in, zero external Python dependencies.

## What SpineLock Enforces

1. **OS-Level Immutable File Locks (`chflags uchg`)**: Locks `CLAUDE.md`, `docs/roadmap.md`, and `docs/architecture.md` at the macOS filesystem level. Any agent attempting to rewrite them hits `Operation not permitted`. Unlocking requires an explicit `--reason` logged to `tasks/plan-changes.log`.
2. **Atomic Parent/Child Scope State Machine**:
   - Rejects closing a parent scope while any child scope is still open (`exit 1`).
   - Rejects closing with `--status pass` unless `--evidence` (test output, commit hash) is attached.
   - Rejects closing non-root scopes unless `--serves` explains how it unblocks its parent.
   - Caps per-scope summary size (`mu <= 1200 bytes`) so agent context stays sharp.
3. **Unplanned Discovery Parking Lot**: Parks side-discoveries in `tasks/current.discoveries.md` via `spinelock discover` instead of letting agents hijack the current task.
4. **SpineLock Pro Cockpit (`spinelock ui`)**: Local browser mission control for live scope trees, one-click lock/unlock toggles with audit prompts, and governance logs.

## Quick Start

```bash
pip install -e .
spinelock init --dir .
spinelock guard lock
```

Open and close scopes with enforced invariants:

```bash
spinelock open tasks/current.progress.json root release-v1 "Ship v1 API with passing tests"
spinelock open tasks/current.progress.json release-v1 fix-auth "Fix JWT refresh race condition"

# Closing parent before child -> REJECTED (exit 1)
spinelock close tasks/current.progress.json release-v1 --status pass --evidence "pytest ok"

# Close child with --evidence and --serves, then close parent -> OK (exit 0)
spinelock close tasks/current.progress.json fix-auth --status pass \
  --evidence "pytest tests/test_auth.py: 12 passed" \
  --serves "Unblocks release-v1 integration test suite"
spinelock close tasks/current.progress.json release-v1 --status pass --evidence "CI green"

# Launch local Mission Control UI
spinelock ui --dir .
```

## Pricing (Open-Core)

- **SpineLock CLI (MIT Open Source):** Free forever.
- **SpineLock Pro Cockpit ($49 one-time):** Local Mission Control UI, live scope tree, one-click OS lock toggles, and audit trail viewer.

## License

MIT — see [LICENSE](LICENSE).
