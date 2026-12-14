from __future__ import annotations

import json
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .core import (
    DEFAULT_LOCKS,
    DEFAULT_MU_MAX_BYTES,
    TERMINAL,
    ProgressStore,
    SpineError,
    is_locked,
    load_progress,
    mu_bytes,
    now_iso,
    set_lock,
    validate_data,
)

COCKPIT_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>SpineLock Pro Cockpit</title>
  <style>
    :root {
      --bg: #0b0e14;
      --surface: #121722;
      --surface-2: #182030;
      --border: #253047;
      --text: #e6edf7;
      --muted: #8b9bb4;
      --accent: #38bdf8;
      --green: #22c55e;
      --amber: #f59e0b;
      --red: #ef4444;
      --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
      --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: var(--sans);
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 16px 24px;
      border-bottom: 1px solid var(--border);
      background: var(--surface);
    }
    .brand { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 16px; }
    .badge {
      font-size: 11px; font-weight: 600; padding: 3px 8px; border-radius: 999px;
      background: rgba(56, 189, 248, 0.14); color: var(--accent); border: 1px solid rgba(56, 189, 248, 0.35);
    }
    .meta { font-family: var(--mono); font-size: 12px; color: var(--muted); }
    main {
      max-width: 1200px;
      margin: 24px auto;
      padding: 0 20px 48px;
      display: grid;
      grid-template-columns: 1.55fr 1fr;
      gap: 20px;
    }
    @media (max-width: 900px) { main { grid-template-columns: 1fr; } }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 18px 20px;
      margin-bottom: 20px;
    }
    .card h2 {
      margin: 0 0 14px;
      font-size: 14px;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--muted);
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .scope-item {
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px 14px;
      margin-bottom: 10px;
    }
    .scope-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .scope-id { font-family: var(--mono); font-weight: 700; font-size: 13px; color: var(--accent); }
    .pill {
      font-family: var(--mono); font-size: 11px; padding: 2px 8px; border-radius: 999px; font-weight: 600;
    }
    .pill.in_progress, .pill.todo { background: rgba(245, 158, 11, 0.15); color: var(--amber); }
    .pill.pass { background: rgba(34, 197, 94, 0.15); color: var(--green); }
    .pill.fail, .pill.blocked { background: rgba(239, 68, 68, 0.15); color: var(--red); }
    .scope-cond { margin: 6px 0 4px; font-size: 13px; }
    .scope-sub { font-family: var(--mono); font-size: 11px; color: var(--muted); }
    .lock-row {
      display: flex; justify-content: space-between; align-items: center;
      padding: 10px 12px; border-radius: 8px; background: var(--surface-2);
      border: 1px solid var(--border); margin-bottom: 8px;
    }
    .lock-file { font-family: var(--mono); font-size: 13px; }
    .lock-state { font-family: var(--mono); font-size: 11px; font-weight: 700; margin-right: 10px; }
    .lock-state.locked { color: var(--green); }
    .lock-state.unlocked { color: var(--amber); }
    button {
      background: var(--surface);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 7px;
      padding: 6px 12px;
      font-size: 12px;
      font-weight: 600;
      cursor: pointer;
    }
    button:hover { border-color: var(--accent); color: var(--accent); }
    button.primary { background: var(--accent); color: #071019; border-color: var(--accent); }
    button.primary:hover { opacity: 0.9; color: #071019; }
    .audit-log {
      font-family: var(--mono);
      font-size: 11px;
      color: var(--muted);
      background: #080b10;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px;
      max-height: 240px;
      overflow: auto;
      white-space: pre-wrap;
    }
    .form-row { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 8px; }
    input {
      width: 100%;
      background: #080b10;
      border: 1px solid var(--border);
      border-radius: 7px;
      padding: 8px 10px;
      color: var(--text);
      font-family: var(--mono);
      font-size: 12px;
    }
    .error-banner {
      display: none;
      background: rgba(239, 68, 68, 0.14);
      border: 1px solid rgba(239, 68, 68, 0.45);
      color: #fca5a5;
      padding: 10px 14px;
      border-radius: 8px;
      margin-bottom: 14px;
      font-family: var(--mono);
      font-size: 12px;
    }
  </style>
</head>
<body>
  <header>
    <div class="brand">
      <span>SpineLock</span>
      <span class="badge">PRO COCKPIT</span>
    </div>
    <div class="meta" id="workspaceMeta">Loading workspace…</div>
  </header>
  <main>
    <section>
      <div id="errorBanner" class="error-banner"></div>
      <div class="card">
        <h2>
          <span>Scope State Machine</span>
          <button onclick="refresh()">Refresh</button>
        </h2>
        <div id="scopeList"></div>
      </div>
      <div class="card">
        <h2>Open New Scope</h2>
        <div class="form-row">
          <input id="newParent" placeholder="parent (root or id)" value="root" />
          <input id="newId" placeholder="scope id (e.g. api-auth)" />
        </div>
        <div style="display:flex;gap:8px;">
          <input id="newCond" placeholder="exit condition (what proves this scope is done?)" />
          <button class="primary" onclick="openScope()">Open</button>
        </div>
      </div>
    </section>
    <section>
      <div class="card">
        <h2>OS Immutable File Guard (uchg)</h2>
        <div id="lockList"></div>
      </div>
      <div class="card">
        <h2>Governance Audit Trail</h2>
        <div id="auditLog" class="audit-log">No lock events recorded yet.</div>
      </div>
    </section>
  </main>
  <script>
    function showError(msg) {
      const el = document.getElementById('errorBanner');
      if (!msg) { el.style.display = 'none'; return; }
      el.textContent = msg;
      el.style.display = 'block';
    }
    async function api(path, body) {
      const res = await fetch(path, body ? {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      } : {});
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Request failed');
      return data;
    }
    async function refresh() {
      try {
        showError('');
        const state = await api('/api/state');
        document.getElementById('workspaceMeta').textContent =
          `${state.root} · updated ${state.updated} · ${state.items.length} scopes`;

        const scopeList = document.getElementById('scopeList');
        if (!state.items.length) {
          scopeList.innerHTML = '<div class="meta">No scopes opened yet. Open a root scope below.</div>';
        } else {
          scopeList.innerHTML = state.items.map(item => `
            <div class="scope-item" style="margin-left:${item.parent === 'root' ? 0 : 20}px">
              <div class="scope-head">
                <span class="scope-id">${item.parent} → ${item.id}</span>
                <div>
                  <span class="pill ${item.status}">${item.status}</span>
                  ${item.status === 'in_progress' || item.status === 'todo'
                    ? `<button style="margin-left:6px" onclick="closeScope('${item.id}', '${item.parent}')">Close</button>`
                    : ''}
                </div>
              </div>
              <div class="scope-cond">${item.cond}</div>
              <div class="scope-sub">
                μ: ${item.mu_bytes}/${state.mu_max_bytes} B
                ${item.evidence ? ` · evidence: ${item.evidence}` : ''}
                ${item.serves ? ` · serves: ${item.serves}` : ''}
              </div>
            </div>
          `).join('');
        }

        const lockList = document.getElementById('lockList');
        lockList.innerHTML = state.locks.map(l => `
          <div class="lock-row">
            <span class="lock-file">${l.file}</span>
            <div>
              <span class="lock-state ${l.locked ? 'locked' : 'unlocked'}">${l.locked ? 'LOCKED' : 'UNLOCKED'}</span>
              <button onclick="toggleLock('${l.file}', ${!l.locked})">${l.locked ? 'Unlock' : 'Lock'}</button>
            </div>
          </div>
        `).join('');

        document.getElementById('auditLog').textContent = state.audit_log || 'No lock events recorded yet.';
      } catch (err) {
        showError(err.message);
      }
    }
    async function toggleLock(file, shouldLock) {
      try {
        let reason = '';
        if (!shouldLock) {
          reason = prompt(`Audit reason for unlocking ${file}:`);
          if (!reason) return;
        }
        await api('/api/lock', { file, lock: shouldLock, reason });
        await refresh();
      } catch (err) { showError(err.message); }
    }
    async function openScope() {
      try {
        const parent = document.getElementById('newParent').value.trim() || 'root';
        const id = document.getElementById('newId').value.trim();
        const cond = document.getElementById('newCond').value.trim();
        if (!id || !cond) return showError('Scope id and exit condition are required.');
        await api('/api/open', { parent, id, cond });
        document.getElementById('newId').value = '';
        document.getElementById('newCond').value = '';
        await refresh();
      } catch (err) { showError(err.message); }
    }
    async function closeScope(id, parent) {
      try {
        const evidence = prompt(`Closing "${id}" as pass. Enter verification evidence (test output / commit):`);
        if (!evidence) return;
        let serves = '';
        if (parent !== 'root') {
          serves = prompt(`Non-root scope "${id}" requires --serves (how it unblocks "${parent}"):`);
          if (!serves) return;
        }
        await api('/api/close', { id, status: 'pass', evidence, serves });
        await refresh();
      } catch (err) { showError(err.message); }
    }
    refresh();
  </script>
</body>
</html>
"""


def run_cockpit(root: Path, progress_file: Path, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> int:
    root = root.resolve()
    progress_file = progress_file.resolve()
    audit_log = root / "tasks" / "plan-changes.log"

    class Handler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: dict) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length else b"{}"
            return json.loads(raw.decode("utf-8"))

        def log_message(self, format: str, *args) -> None:
            return

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                body = COCKPIT_HTML.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if parsed.path == "/api/state":
                try:
                    data = load_progress(progress_file)
                    items = [dict(i, mu_bytes=mu_bytes(i)) for i in data.get("items", [])]
                    locks = []
                    for rel in DEFAULT_LOCKS:
                        fp = root / rel
                        if fp.exists():
                            locks.append({"file": rel, "locked": is_locked(fp)})
                    log_text = audit_log.read_text(encoding="utf-8") if audit_log.exists() else ""
                    self._send_json(
                        HTTPStatus.OK,
                        {
                            "root": str(root),
                            "updated": data.get("updated", ""),
                            "mu_max_bytes": data.get("mu_max_bytes", DEFAULT_MU_MAX_BYTES),
                            "items": items,
                            "locks": locks,
                            "audit_log": log_text,
                        },
                    )
                except Exception as exc:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            try:
                body = self._read_json()
                if parsed.path == "/api/lock":
                    rel = body.get("file", "")
                    if rel not in DEFAULT_LOCKS:
                        raise SpineError(f"Unsupported lock target: {rel}")
                    target = root / rel
                    lock = bool(body.get("lock"))
                    reason = (body.get("reason") or "").strip()
                    if not lock and not reason:
                        raise SpineError("Unlocking requires an audit reason.")
                    set_lock(target, lock, audit_log, reason)
                    self._send_json(HTTPStatus.OK, {"ok": True})
                    return

                if parsed.path == "/api/open":
                    with ProgressStore(progress_file) as data:
                        ids = {i["id"]: i for i in data["items"]}
                        iid = (body.get("id") or "").strip()
                        parent = (body.get("parent") or "root").strip()
                        cond = (body.get("cond") or "").strip()
                        if not iid or iid in ids:
                            raise SpineError(f"Invalid or duplicate scope id: {iid}")
                        if parent != "root" and (parent not in ids or ids[parent]["status"] in TERMINAL):
                            raise SpineError(f"Parent unavailable: {parent}")
                        data["items"].append(
                            {
                                "id": iid,
                                "parent": parent,
                                "cond": cond,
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
                    self._send_json(HTTPStatus.OK, {"ok": True})
                    return

                if parsed.path == "/api/close":
                    with ProgressStore(progress_file) as data:
                        ids = {i["id"]: i for i in data["items"]}
                        iid = (body.get("id") or "").strip()
                        if iid not in ids:
                            raise SpineError(f"Scope not found: {iid}")
                        item = ids[iid]
                        item["status"] = body.get("status", "pass")
                        item["evidence"] = (body.get("evidence") or "").strip()
                        item["note"] = (body.get("note") or "").strip()
                        item["serves"] = (body.get("serves") or "").strip()
                        item["closed_at"] = now_iso()
                        errs = validate_data(data)
                        if errs:
                            raise SpineError("; ".join(errs))
                    self._send_json(HTTPStatus.OK, {"ok": True})
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})

    server = ThreadingHTTPServer((host, port), Handler)
    url = f"http://{host}:{port}"
    print(f"SpineLock Pro Cockpit running at {url} (workspace: {root})")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped SpineLock Pro Cockpit.")
    finally:
        server.server_close()
    return 0
