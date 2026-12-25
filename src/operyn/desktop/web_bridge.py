#!/usr/bin/env python3
"""Secure loopback-only HTTP/JSON bridge connecting the Operyn Elite UI to OperynService.

Security properties:
  - Binds strictly to 127.0.0.1 on an ephemeral port (0).
  - Random per-session X-Operyn-Token generated via secrets.token_urlsafe(32).
  - All OperynService / SQLite WAL calls execute on a dedicated single service thread.
  - Strict Content-Security-Policy (self + data: only; zero external requests).
  - Zero plaintext API keys ever returned in any JSON response.
  - Zero host modifications, zero silent paid API calls, zero fabricated completions.
"""
from __future__ import annotations

import hmac
import http.server
import json
import mimetypes
import os
import queue
import secrets
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

_SRC_DIR = str(Path(__file__).resolve().parents[2])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from operyn.app_service import OperynService
from operyn.identity.win_vault import SecretVault, redact_secrets
from operyn.models.providers import PROVIDER_TEMPLATES, ROLES
from operyn.models.router import FIXTURE_ID

UI_WEB_DIR = Path(__file__).resolve().parent / "ui_web"

CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "font-src 'self' data:; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'none'"
)


class _ServiceExecutor:
    """Runs all OperynService calls on a single dedicated thread (SQLite safe)."""

    def __init__(self, factory: Callable[[], OperynService]):
        self._q: queue.Queue[tuple[Callable[[OperynService], Any], queue.Queue[tuple[bool, Any]]] | None] = queue.Queue()
        self._ready = threading.Event()
        self._init_error: Exception | None = None
        self._thread = threading.Thread(target=self._run, args=(factory,), daemon=True, name="operyn-service-thread")
        self._thread.start()
        self._ready.wait(timeout=15.0)
        if self._init_error is not None:
            raise self._init_error

    def _run(self, factory: Callable[[], OperynService]) -> None:
        try:
            svc = factory()
        except Exception as exc:
            self._init_error = exc
            self._ready.set()
            return
        self._ready.set()
        try:
            while True:
                item = self._q.get()
                if item is None:
                    break
                fn, reply_q = item
                try:
                    reply_q.put((True, fn(svc)))
                except Exception as exc:
                    reply_q.put((False, exc))
        finally:
            try:
                svc.close()
            except Exception:
                pass

    def call(self, fn: Callable[[OperynService], Any], timeout: float = 60.0) -> Any:
        reply_q: queue.Queue[tuple[bool, Any]] = queue.Queue(maxsize=1)
        self._q.put((fn, reply_q))
        ok, val = reply_q.get(timeout=timeout)
        if not ok:
            raise val
        return val

    def shutdown(self) -> None:
        self._q.put(None)
        self._thread.join(timeout=5.0)


def _snapshot_state(svc: OperynService) -> dict[str, Any]:
    """Build complete, sanitized live UI snapshot directly from OperynService."""
    active_proj = svc.get_active_project()
    projects = svc.list_projects()
    plan = svc.get_latest_plan(active_proj["project_id"]) if active_proj else None
    tasks = svc.list_tasks(active_proj["project_id"]) if active_proj else []
    messages = svc.get_messages(active_proj["project_id"]) if active_proj else []
    artifacts = svc.list_artifacts(active_proj["project_id"]) if active_proj else []
    checkpoints = svc.list_checkpoints(active_proj["project_id"]) if active_proj else []
    decisions = svc.list_decisions(active_proj["project_id"]) if active_proj else []
    build_logs = svc.list_build_logs(active_proj["project_id"], limit=60) if active_proj else []
    approvals = svc.list_approvals()
    audit_events = svc.list_audit_events(limit=60)
    gov = svc.get_brain_governance_status()
    providers = svc.list_provider_profiles()
    roles = svc.get_role_routing_summary()
    team = svc.team_snapshot()
    vm_caps = svc._cached_vm_caps
    vm_instances = svc.list_vm_instances()
    resources = svc._cached_inventory
    files = svc.list_project_files() if active_proj else []

    return {
        "active_project": active_proj,
        "projects": projects,
        "plan": plan,
        "tasks": tasks,
        "messages": messages,
        "artifacts": artifacts,
        "checkpoints": checkpoints,
        "decisions": decisions,
        "build_logs": build_logs,
        "files": files,
        "diff": svc.get_diff() if active_proj else "",
        "approvals": approvals,
        "pending_approvals": sum(1 for a in approvals if a["status"] == "PENDING"),
        "audit_events": audit_events,
        "audit_intact": svc.verify_audit_chain(),
        "governance": gov,
        "model_catalog": svc.get_model_catalog(),
        "active_model": svc.get_active_model(),
        "provider_templates": PROVIDER_TEMPLATES,
        "providers": providers,
        "roles": roles,
        "role_names": list(ROLES),
        "fixture_id": FIXTURE_ID,
        "vault_backend": svc.secret_vault.backend_name,
        "adapters": svc.get_adapter_statuses(),
        "vault_refs": svc.get_vault_refs(),
        "team": team,
        "vm_caps": vm_caps,
        "vm_instances": vm_instances,
        "resources": resources,
        "meter": {
            "prompt_tokens": svc.meter.prompt_tokens,
            "completion_tokens": svc.meter.completion_tokens,
            "est_cost_usd": svc.meter.est_cost_usd,
            "calls": svc.meter.calls,
        },
        "flags": {
            "offline_mode": svc.offline_mode,
            "paused": svc.paused,
            "cancelled": svc.cancelled,
            "emergency_stopped": svc.emergency_stopped,
            "lifecycle_state": svc.lifecycle_state,
            "last_test_result": svc._last_test_result,
            "last_concurrency": svc._last_concurrency_report,
            "last_finalizer_gate": (svc._last_finalizer_report or {}).get("pipeline_gate"),
        },
        "context_telemetry": svc.get_context_telemetry(active_proj["project_id"]) if active_proj else {"entries": [], "total_scoped_tokens": 0, "total_full_tokens": 0, "total_saved_tokens": 0, "avg_savings_pct": 0.0},
        "settings": {
            "theme": svc.settings.theme,
            "font_scale": svc.settings.font_scale,
            "reduced_motion": svc.settings.reduced_motion,
            "owner_ram_reserve_mib": svc.settings.owner_ram_reserve_mib,
            "owner_disk_reserve_gb": svc.settings.owner_disk_reserve_gb,
            "motion_mode": svc._kv_get("motion_mode", "smooth"),
        },
        "protected_main_policy": svc.check_protected_main_policy(),
        "ts": time.strftime("%H:%M", time.localtime()),
    }


def _dispatch_api(svc: OperynService, path: str, body: dict[str, Any]) -> dict[str, Any]:
    """Dispatch authenticated JSON API requests to real OperynService methods."""
    if path == "/api/state":
        return _snapshot_state(svc)

    if path == "/api/probe":
        svc.get_live_resources(refresh=True)
        svc.probe_vm_runtime(refresh=True)
        return _snapshot_state(svc)

    if path == "/api/projects/demo":
        proj = svc.create_disposable_demo_project()
        return {"project": proj, "state": _snapshot_state(svc)}

    if path == "/api/projects/select":
        proj = svc.select_project(str(body["project_id"]))
        return {"project": proj, "state": _snapshot_state(svc)}

    if path == "/api/projects/open":
        rp = str(body.get("root_path", "")).strip()
        name = str(body.get("name", "")).strip() or Path(rp).name
        proj = svc.register_project(name=name, root_path=rp, branch="worker/local-open", is_disposable=False)
        return {"project": proj, "state": _snapshot_state(svc)}

    if path == "/api/files/read":
        rel = str(body.get("rel_path", ""))
        return {"rel_path": rel, "content": svc.read_project_file(rel)}

    if path == "/api/chat/send":
        text = str(body.get("prompt", ""))
        priv = bool(body.get("contains_private_context", False))
        res = svc.send_prompt(text, contains_private_context=priv)
        return {"reply": res, "state": _snapshot_state(svc)}

    if path == "/api/chat/cancel":
        return {"result": svc.cancel_active_stream(), "state": _snapshot_state(svc)}

    if path == "/api/models/select":
        m = svc.set_model(str(body["model_id"]))
        return {"model": m, "state": _snapshot_state(svc)}

    if path == "/api/plan/create":
        prompt = body.get("prompt")
        plan = svc.create_plan(str(prompt) if prompt else None)
        return {"plan": plan, "state": _snapshot_state(svc)}

    if path == "/api/plan/replan":
        plan = svc.replan(str(body.get("blocker_note", "")), prompt=str(body["prompt"]) if body.get("prompt") else None)
        return {"plan": plan, "state": _snapshot_state(svc)}

    if path == "/api/plan/export":
        return {"brain_plan": svc.export_active_brain_plan()}

    if path == "/api/autonomous/run":
        res = svc.run_autonomous_build(
            str(body.get("goal", "")),
            auto_approve=bool(body.get("auto_approve", False)),
            max_workers=int(body.get("max_workers", 4)),
            max_repair_rounds=int(body.get("max_repair_rounds", 2)),
        )
        return {"result": res, "state": _snapshot_state(svc)}

    if path == "/api/cce/correction":
        rec = svc.record_user_correction(str(body["key"]), str(body["value"]))
        return {"correction": rec, "state": _snapshot_state(svc)}

    if path == "/api/cce/telemetry":
        return {"telemetry": svc.get_context_telemetry()}

    if path == "/api/plan/approve":
        plan = svc.approve_plan(note=str(body.get("note", "Approved in Operyn Elite UI")))
        return {"plan": plan, "state": _snapshot_state(svc)}

    if path == "/api/plan/reject":
        plan = svc.reject_plan(note=str(body.get("note", "Rejected in Operyn Elite UI")))
        return {"plan": plan, "state": _snapshot_state(svc)}

    if path == "/api/orch/run-next":
        res = svc.run_next_task(simulate_failure=body.get("simulate_failure"))
        return {"result": res, "state": _snapshot_state(svc)}

    if path == "/api/orch/run-all":
        res = svc.run_all_tasks()
        return {"results": res, "state": _snapshot_state(svc)}

    if path == "/api/orch/pause":
        svc.pause_orchestrator(bool(body.get("paused", not svc.paused)))
        return {"state": _snapshot_state(svc)}

    if path == "/api/orch/cancel":
        svc.cancel_orchestrator()
        return {"state": _snapshot_state(svc)}

    if path == "/api/orch/retry":
        res = svc.retry_task(str(body["task_id"]))
        return {"result": res, "state": _snapshot_state(svc)}

    if path == "/api/runner/exec":
        import shlex
        raw = str(body.get("command", "")).strip()
        argv = shlex.split(raw)
        if argv and argv[0] in {"python", "python3"}:
            argv[0] = sys.executable
        res = svc.run_custom_command(argv)
        return {"result": res, "state": _snapshot_state(svc)}

    if path == "/api/finalizer/run":
        rep = svc.run_finalizer()
        return {"report": rep, "state": _snapshot_state(svc)}

    if path == "/api/finalizer/commit":
        res = svc.commit_worker_branch(str(body.get("message", "fix: verified local fixture changes via Operyn Finalizer")))
        return {"commit": res, "state": _snapshot_state(svc)}

    if path == "/api/cce/search":
        return svc.search_cce(str(body.get("query", "")))

    if path == "/api/cce/backup":
        res = svc.verify_backup_restore()
        return {"backup": res, "state": _snapshot_state(svc)}

    if path == "/api/approvals/resolve":
        res = svc.resolve_approval(str(body["approval_id"]), allow=bool(body["allow"]), note=str(body.get("note", "Owner decision")))
        return {"approval": res, "state": _snapshot_state(svc)}

    if path == "/api/audit/verify":
        return {"intact": svc.verify_audit_chain(), "count": len(svc.audit.events)}

    if path == "/api/emergency/stop":
        svc.emergency_stop()
        return {"state": _snapshot_state(svc)}

    if path == "/api/emergency/reset":
        svc.reset_emergency_stop()
        return {"state": _snapshot_state(svc)}

    if path == "/api/providers/save":
        saved = svc.save_provider_profile(
            profile_id=body.get("profile_id") or None,
            name=str(body.get("name", "")),
            provider_type=str(body.get("provider_type", "openai")),
            endpoint=str(body.get("endpoint", "")),
            model_id=str(body.get("model_id", "")),
            auth_mode=str(body.get("auth_mode", "bearer")),
            api_key_plaintext=body.get("api_key") or None,
            enabled=bool(body.get("enabled", True)),
            timeout_s=int(body.get("timeout_s", 20)),
            rate_limit_rpm=int(body.get("rate_limit_rpm", 30)),
            max_tokens_per_call=int(body.get("max_tokens_per_call", 1024)),
            spending_cap_usd=float(body.get("spending_cap_usd", 1.0)),
            allow_private_context=bool(body.get("allow_private_context", False)),
        )
        return {"profile": saved, "state": _snapshot_state(svc)}

    if path == "/api/providers/delete-key":
        ok = svc.delete_provider_key(str(body["profile_id"]))
        return {"deleted": ok, "state": _snapshot_state(svc)}

    if path == "/api/providers/delete":
        ok = svc.delete_provider_profile(str(body["profile_id"]))
        return {"deleted": ok, "state": _snapshot_state(svc)}

    if path == "/api/providers/test":
        res = svc.test_provider_profile(str(body["profile_id"]), confirmed_may_bill=bool(body.get("confirmed_may_bill", False)))
        return {
            "result": {
                "ok": res.ok,
                "http_status": res.http_status,
                "latency_ms": res.latency_ms,
                "prompt_tokens": res.prompt_tokens,
                "completion_tokens": res.completion_tokens,
                "est_cost_usd": res.est_cost_usd,
                "text": res.text,
                "error_kind": res.error_kind,
                "error_detail": res.error_detail,
                "simulated": res.simulated,
            },
            "state": _snapshot_state(svc),
        }

    if path == "/api/providers/ollama-scan":
        return {"models": svc.discover_ollama_models(str(body.get("endpoint", "http://127.0.0.1:11434")))}

    if path == "/api/routing/save":
        role = str(body["role"])
        primary_id = str(body["primary_id"])
        fallback_ids = list(body.get("fallback_ids", []))
        svc.set_role_assignment(role, primary_id, fallback_ids)
        return {"state": _snapshot_state(svc)}

    if path == "/api/vm/probe":
        svc.probe_vm_runtime(refresh=True)
        return {"state": _snapshot_state(svc)}

    if path == "/api/vm/registry":
        caps = svc.probe_vm_runtime(refresh=True)
        return {"caps": caps, "backends": caps.get("backends", []), "state": _snapshot_state(svc)}

    if path == "/api/vm/browser/create":
        inst = svc.create_browser_workspace(
            str(body.get("name", "Isolated Browser Guest")),
            width=int(body.get("width", 1024)),
            height=int(body.get("height", 640)),
            accent_hex=str(body.get("accent_hex", "#a78bfa")),
            network_mode=str(body.get("network_mode", "OFFLINE")),
            egress_allowlist=list(body.get("egress_allowlist", [])),
        )
        return {"vm": inst, "state": _snapshot_state(svc)}

    if path == "/api/vm/viewer/open":
        sess = svc.vm_open_viewer(str(body["vm_id"]), ttl_s=float(body.get("ttl_s", 60.0)))
        return {"viewer": sess, "state": _snapshot_state(svc)}

    if path == "/api/vm/viewer/input":
        res = svc.vm_human_input(
            str(body["vm_id"]),
            viewer_token=str(body.get("viewer_token", "")),
            lease_id=str(body.get("lease_id", "")),
            seq=int(body.get("seq", 0)),
            event=dict(body.get("event") or {}),
        )
        return {"result": res}

    if path == "/api/vm/viewer/resize":
        meta = svc.vm_resize(str(body["vm_id"]), int(body["width"]), int(body["height"]))
        return {"frame": meta, "state": _snapshot_state(svc)}

    if path == "/api/vm/viewer/navigate":
        res = svc.vm_navigate(str(body["vm_id"]), str(body["url"]))
        return {"result": res, "state": _snapshot_state(svc)}

    if path == "/api/vm/viewer/heartbeat":
        return svc.vm_viewer_heartbeat(str(body["vm_id"]), str(body.get("viewer_token", "")))

    if path == "/api/vm/viewer/disconnect":
        released = svc.vm_viewer_disconnect(str(body["vm_id"]))
        return {"released_keys": released, "state": _snapshot_state(svc)}

    if path == "/api/vm/agent-input":
        res = svc.vm_agent_input(
            str(body["vm_id"]),
            dict(body.get("event") or {}),
            expected_lease_id=body.get("expected_lease_id"),
        )
        return {"result": res}

    if path == "/api/vm/guest-state":
        return {"guest": svc.vm_read_guest_state(str(body["vm_id"]))}

    if path == "/api/vm/create":
        inst = svc.vm_create(
            str(body.get("name", "Local Sandbox")),
            require_kernel_vm=bool(body.get("require_kernel_vm", False)),
            cpu_limit=int(body.get("cpu_limit", 2)),
            ram_limit_mib=int(body.get("ram_limit_mib", 512)),
            disk_limit_mib=int(body.get("disk_limit_mib", 256)),
            network_mode=str(body.get("network_mode", "OFFLINE")),
        )
        return {"vm": inst, "state": _snapshot_state(svc)}

    if path == "/api/vm/action":
        res = svc.vm_action(str(body["vm_id"]), str(body["action"]))
        return {"vm": res, "state": _snapshot_state(svc)}

    if path == "/api/vm/exec":
        import shlex
        argv = shlex.split(str(body.get("command", "")).strip())
        if argv and argv[0] in {"python", "python3"}:
            argv[0] = sys.executable
        res = svc.vm_exec(str(body["vm_id"]), argv, by_agent=bool(body.get("by_agent", True)))
        return {"result": res, "state": _snapshot_state(svc)}

    if path == "/api/vm/snapshot":
        meta = svc.vm_snapshot(str(body["vm_id"]), label=str(body.get("label", "ui")))
        return {"snapshot": meta, "state": _snapshot_state(svc)}

    if path == "/api/vm/restore":
        svc.vm_restore(str(body["vm_id"]), str(body["snap_id"]))
        return {"state": _snapshot_state(svc)}

    if path == "/api/vm/network":
        inst = svc.vm_set_network(str(body["vm_id"]), str(body["mode"]), list(body.get("allowlist", [])))
        return {"vm": inst, "state": _snapshot_state(svc)}

    if path == "/api/team/create":
        tid = svc.team_create(str(body.get("name", "Operyn Local Sim Team")))
        return {"team_id": tid, "state": _snapshot_state(svc)}

    if path == "/api/team/add-member":
        teams = list(svc.team.teams.keys())
        tid = str(body.get("team_id") or (teams[0] if teams else svc.team_create("Operyn Local Sim Team")))
        svc.team_simulate_join_and_approve(tid, str(body.get("user_id", "sim-peer-user")))
        return {"state": _snapshot_state(svc)}

    if path == "/api/team/toggle-consent":
        tid = str(body["team_id"])
        uid = str(body.get("user_id", "sim-peer-user"))
        dev = str(body.get("device_id", "sim-dev-1"))
        cur = svc.team.teams[tid]["devices"].get(dev, {}).get("active", False)
        svc.team_toggle_device_consent(tid, uid, dev, consent=not cur)
        return {"state": _snapshot_state(svc)}

    if path == "/api/team/revoke":
        svc.team_revoke_member(str(body["team_id"]), str(body.get("user_id", "sim-peer-user")))
        return {"state": _snapshot_state(svc)}

    if path == "/api/settings/save":
        if "offline_mode" in body:
            svc.set_offline_mode(bool(body["offline_mode"]))
        if "motion_mode" in body and body["motion_mode"] in {"smooth", "reduced", "off"}:
            svc._kv_set("motion_mode", body["motion_mode"])
            svc.update_settings(reduced_motion=(body["motion_mode"] != "smooth"))
        kwargs: dict[str, Any] = {}
        for k in ("font_scale", "owner_ram_reserve_mib", "owner_disk_reserve_gb"):
            if k in body and body[k] is not None:
                kwargs[k] = body[k]
        if kwargs:
            svc.update_settings(**kwargs)
        return {"state": _snapshot_state(svc)}

    raise KeyError(f"Unknown API endpoint: {path}")


class OperynWebBridgeServer:
    """Loopback-only authenticated HTTP server hosting the Operyn Elite UI."""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        secret_vault: SecretVault | None = None,
        ui_dir: Path | None = None,
        port: int = 0,
    ):
        self.ui_dir = Path(ui_dir or UI_WEB_DIR).resolve()
        self.token = secrets.token_urlsafe(32)
        self.executor = _ServiceExecutor(lambda: OperynService(data_dir=data_dir, secret_vault=secret_vault))
        self.httpd = self._build_server(port)
        self.port = int(self.httpd.server_address[1])
        self.url = f"http://127.0.0.1:{self.port}/"
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True, name="operyn-bridge-http")

    def _build_server(self, port: int) -> socketserver.ThreadingTCPServer:
        bridge = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                pass

            def _send_headers(self, status: int, content_type: str, length: int) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(length))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", CSP_HEADER)
                self.end_headers()

            def _send_json(self, status: int, payload: dict[str, Any]) -> None:
                raw = json.dumps(payload, default=str).encode("utf-8")
                try:
                    self._send_headers(status, "application/json; charset=utf-8", len(raw))
                    self.wfile.write(raw)
                except (ConnectionAbortedError, BrokenPipeError, ConnectionResetError):
                    pass

            def _check_token(self) -> bool:
                tok = self.headers.get("X-Operyn-Token", "")
                return bool(tok) and hmac.compare_digest(tok, bridge.token)

            def do_GET(self) -> None:
                clean_path = self.path.split("?", 1)[0]
                if clean_path == "/api/vm/viewer/frame":
                    if not self._check_token():
                        self._send_json(401, {"error": "Unauthorized"})
                        return
                    import urllib.parse
                    qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                    vm_id = (qs.get("vm_id") or [""])[0]
                    vtok = (qs.get("viewer_token") or [""])[0] or self.headers.get("X-Operyn-Viewer-Token", "")
                    if not vm_id:
                        self._send_json(400, {"error": "vm_id required"})
                        return
                    try:
                        frame = bridge.executor.call(lambda svc: svc.vm_capture_frame(vm_id, viewer_token=vtok or None), timeout=15.0)
                        if frame is None:
                            self.send_response(204)
                            self.send_header("X-Operyn-Stream-Status", "NO_LIVE_STREAM")
                            self.send_header("Cache-Control", "no-store")
                            self.end_headers()
                            return
                        stats = bridge.executor.call(lambda svc: svc.vm_manager.stream_broker.stream_stats(vm_id))
                        lease = bridge.executor.call(lambda svc: svc.vm_manager._handoffs[vm_id].status_dict())
                        self.send_response(200)
                        self.send_header("Content-Type", frame.mime_type)
                        self.send_header("Content-Length", str(len(frame.data)))
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("X-Content-Type-Options", "nosniff")
                        self.send_header("X-Operyn-Frame-Seq", str(frame.seq))
                        self.send_header("X-Operyn-Frame-Digest", frame.sha256)
                        self.send_header("X-Operyn-Width", str(frame.width))
                        self.send_header("X-Operyn-Height", str(frame.height))
                        self.send_header("X-Operyn-FPS", str(stats.get("fps", 0.0)))
                        self.send_header("X-Operyn-Latency-Ms", str(round(frame.latency_ms, 1)))
                        self.send_header("X-Operyn-Controller", str(lease.get("controller", "AGENT")))
                        self.send_header("X-Operyn-Source", str(frame.source_kind))
                        self.end_headers()
                        self.wfile.write(frame.data)
                    except PermissionError as exc:
                        self._send_json(403, {"error": str(exc)})
                    except KeyError as exc:
                        self._send_json(404, {"error": str(exc)})
                    except (ConnectionAbortedError, BrokenPipeError, ConnectionResetError):
                        pass
                    except Exception as exc:
                        self._send_json(500, {"error": redact_secrets(str(exc))})
                    return
                if clean_path == "/api/health":
                    self._send_json(200, {"ok": True, "app": "operyn-elite", "loopback_only": True})
                    return
                if clean_path == "/api/state":
                    if not self._check_token():
                        self._send_json(401, {"error": "Unauthorized"})
                        return
                    try:
                        data = bridge.executor.call(_snapshot_state)
                        self._send_json(200, data)
                    except (ConnectionAbortedError, BrokenPipeError, ConnectionResetError):
                        pass
                    except Exception as exc:
                        self._send_json(500, {"error": redact_secrets(str(exc))})
                    return

                rel = "index.html" if clean_path in {"", "/"} else clean_path.lstrip("/")
                target = (bridge.ui_dir / rel).resolve()
                if not target.is_relative_to(bridge.ui_dir) or not target.is_file():
                    self._send_json(404, {"error": "Not found"})
                    return
                data = target.read_bytes()
                if target.name == "index.html":
                    html = data.decode("utf-8").replace(
                        "</head>",
                        f'<meta name="operyn-token" content="{bridge.token}"></head>',
                        1,
                    )
                    data = html.encode("utf-8")
                    ctype = "text/html; charset=utf-8"
                elif target.suffix == ".ttf":
                    ctype = "font/ttf"
                elif target.suffix == ".css":
                    ctype = "text/css; charset=utf-8"
                elif target.suffix == ".js":
                    ctype = "application/javascript; charset=utf-8"
                else:
                    ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
                self._send_headers(200, ctype, len(data))
                self.wfile.write(data)

            def do_POST(self) -> None:
                clean_path = self.path.split("?", 1)[0]
                if not self._check_token():
                    self._send_json(401, {"error": "Unauthorized"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    raw = self.rfile.read(length) if length > 0 else b"{}"
                    body = json.loads(raw.decode("utf-8")) if raw else {}
                    result = bridge.executor.call(lambda svc: _dispatch_api(svc, clean_path, body))
                    self._send_json(200, result)
                except (ConnectionAbortedError, BrokenPipeError, ConnectionResetError):
                    pass
                except KeyError as exc:
                    self._send_json(404, {"error": str(exc)})
                except (PermissionError, ValueError) as exc:
                    self._send_json(400, {"error": redact_secrets(str(exc))})
                except Exception as exc:
                    self._send_json(500, {"error": redact_secrets(str(exc))})

        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            daemon_threads = True

        return Server(("127.0.0.1", port), Handler)

    def start(self) -> str:
        self._thread.start()
        return self.url

    def stop(self) -> None:
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass
        self.executor.shutdown()


def find_edge_or_chrome() -> str | None:
    """Locate Windows WebView2/Edge or Chrome binary for native --app desktop window."""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    return shutil.which("msedge") or shutil.which("chrome")


def launch_native_desktop_ui(data_dir: Path | str | None = None, on_close_callback: Callable[[], None] | None = None) -> int:
    """Launch Operyn Elite as a dedicated native Windows --app window backed by OperynService."""
    browser = find_edge_or_chrome()
    if not browser:
        # Fallback cleanly to stdlib tkinter workbench if Edge/Chrome absent
        from operyn.desktop.app import launch_app
        return launch_app(data_dir=data_dir, on_close_callback=on_close_callback)

    bridge = OperynWebBridgeServer(data_dir=data_dir)
    url = bridge.start()
    profile_dir = Path(tempfile.gettempdir()) / f"operyn_elite_win_{os.getpid()}"
    profile_dir.mkdir(parents=True, exist_ok=True)
    args = [
        browser,
        f"--app={url}",
        "--window-size=1440,900",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        "--disable-sync",
        "--disable-background-networking",
    ]
    try:
        proc = subprocess.Popen(args)
        proc.wait()
    finally:
        bridge.stop()
        shutil.rmtree(profile_dir, ignore_errors=True)
        if on_close_callback is not None:
            on_close_callback()
    return 0


if __name__ == "__main__":
    raise SystemExit(launch_native_desktop_ui())
