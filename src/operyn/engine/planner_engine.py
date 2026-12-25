#!/usr/bin/env python3
"""Model-assisted Master Planner with strict DAG validation, security policy checks,
dynamic replanning, .brain-compatible export, and honest offline FIXTURE fallback.

Fixes Defect C: replaces fixed 3-task sequential demo plans with genuine DAG planning
driven by the configured `planner` model role and scoped CCE context.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path
from typing import Any

from operyn.builder.runner import DISALLOWED_FIRST
from operyn.engine.context_engine import ContextBundle
from operyn.models.router import FIXTURE_ID, MultiRoleModelRouter
from operyn.orchestrator.planner import topological_waves

PLANNER_SYSTEM_PROMPT = """You are Operyn Elite's Master Planner.
Decompose the user's software-building goal into a parallel, dependency-aware DAG of scoped tasks.
Return ONLY a single JSON object (no prose, no markdown fences) matching this exact schema:
{
  "summary": "short architectural summary",
  "clarifying_questions": [],
  "interfaces": ["shared contract descriptions"],
  "integration_test_command": ["python", "-m", "unittest", "discover", "-v"],
  "tasks": [
    {
      "id": "T1",
      "title": "concise task title",
      "instructions": "exact files/behavior to implement",
      "deps": [],
      "worker_role": "worker",
      "owned_files": ["relative/path.py"],
      "acceptance_criteria": ["measurable outcome"],
      "verification_command": ["python", "-m", "unittest", "test_x.py"],
      "resource_req": {"cpu_cores": 1, "ram_mib": 256, "needs_gpu": false}
    }
  ]
}
RULES:
- Independent tasks MUST have deps=[] so Operyn runs them concurrently in parallel worktrees.
- NEVER assign the same file in owned_files to two tasks in the same parallel wave (exclusive ownership).
- NEVER use '..', absolute paths, '.git/', or protected branches (main/master).
- NEVER use disallowed commands (rm, del, format, shutdown, curl, wget).
- Every verification_command and integration_test_command MUST be an argv array of real executable checks.
"""


def _extract_json_object(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    # Strip optional ```json ... ``` fence
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if m:
        text = m.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]
    obj = json.loads(text)
    if not isinstance(obj, dict):
        raise ValueError("Planner output must be a JSON object.")
    return obj


def _validate_safe_rel(path_str: str) -> str:
    clean = path_str.replace("\\", "/").strip()
    if not clean or "\x00" in clean:
        raise ValueError(f"Empty or invalid owned file path: {path_str!r}")
    if Path(clean).is_absolute() or clean.startswith("/") or clean.startswith("..") or ".." in Path(clean).parts:
        raise PermissionError(f"Unsafe path traversal in plan owned_files: {path_str!r}")
    while clean.startswith("./"):
        clean = clean[2:]
    if not clean or clean.startswith(".git/") or clean == ".git":
        raise PermissionError(f"Plan may not own .git metadata or empty path: {path_str!r}")
    return clean


def _validate_command_argv(argv: Any, label: str) -> list[str]:
    if argv is None or argv == []:
        return []
    if not isinstance(argv, list) or not all(isinstance(x, str) and x.strip() for x in argv):
        raise ValueError(f"{label} must be a list of non-empty strings.")
    head = Path(argv[0]).name.lower().removesuffix(".exe")
    if head in DISALLOWED_FIRST:
        raise PermissionError(f"Blocked command in plan {label}: {argv[0]}")
    return list(argv)


def validate_plan_payload(payload: dict[str, Any]) -> tuple[dict[str, Any], list[list[str]]]:
    """Validate structure, DAG acyclicity, exclusive per-wave ownership, and command/path security."""
    tasks = payload.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("Plan must contain a non-empty 'tasks' list.")

    seen_ids: set[str] = set()
    norm_tasks: list[dict[str, Any]] = []
    for idx, t in enumerate(tasks, 1):
        if not isinstance(t, dict):
            raise ValueError(f"Task #{idx} must be an object.")
        tid = str(t.get("id") or f"T{idx}").strip()
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", tid):
            raise ValueError(f"Invalid task id: {tid!r}")
        if tid in seen_ids:
            raise ValueError(f"Duplicate task id: {tid!r}")
        seen_ids.add(tid)

        title = str(t.get("title") or "").strip()
        if not title:
            raise ValueError(f"Task {tid} missing title.")
        deps = [str(d).strip() for d in (t.get("deps") or []) if str(d).strip()]
        owned_raw = t.get("owned_files") or []
        if not isinstance(owned_raw, list):
            raise ValueError(f"Task {tid} owned_files must be a list.")
        owned = []
        for fp in owned_raw:
            s = str(fp).strip()
            if s.startswith("__"):
                owned.append(s)
            else:
                owned.append(_validate_safe_rel(s))

        acc = t.get("acceptance_criteria") or t.get("acceptance") or []
        if isinstance(acc, str):
            acc = [acc]
        acc_list = [str(a).strip() for a in acc if str(a).strip()]
        if not acc_list:
            acc_list = [f"Complete {title} with passing verification"]

        vcmd = _validate_command_argv(t.get("verification_command"), f"task {tid} verification_command")
        res_req = t.get("resource_req") if isinstance(t.get("resource_req"), dict) else {}

        norm_tasks.append({
            "id": tid,
            "title": title,
            "instructions": str(t.get("instructions") or title).strip(),
            "deps": deps,
            "worker_role": str(t.get("worker_role") or "worker"),
            "owned_files": owned,
            "acceptance_criteria": acc_list,
            "verification_command": vcmd,
            "resource_req": {
                "cpu_cores": int(res_req.get("cpu_cores", 1)),
                "ram_mib": int(res_req.get("ram_mib", 256)),
                "needs_gpu": bool(res_req.get("needs_gpu", False)),
            },
        })

    # Validate DAG topology (raises on unknown deps or cycle)
    waves = topological_waves([{"id": t["id"], "deps": t["deps"]} for t in norm_tasks])

    # Enforce exclusive file ownership across concurrent tasks inside the SAME wave
    by_id = {t["id"]: t for t in norm_tasks}
    for w_idx, wave in enumerate(waves, 1):
        owners: dict[str, str] = {}
        for tid in wave:
            for f in by_id[tid]["owned_files"]:
                if f.startswith("__"):
                    continue
                if f in owners:
                    raise ValueError(
                        f"Parallel ownership conflict in wave {w_idx}: '{f}' claimed by both {owners[f]} and {tid}. "
                        "Assign exclusive files or add a dependency edge."
                    )
                owners[f] = tid

    int_cmd = _validate_command_argv(payload.get("integration_test_command"), "integration_test_command")
    clean = {
        "summary": str(payload.get("summary") or "").strip(),
        "clarifying_questions": [str(q) for q in (payload.get("clarifying_questions") or []) if str(q).strip()],
        "interfaces": [str(x) for x in (payload.get("interfaces") or []) if str(x).strip()],
        "integration_test_command": int_cmd,
        "tasks": norm_tasks,
    }
    return clean, waves


def export_brain_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Export a versioned, .brain-compatible task plan dictionary."""
    return {
        "schema_version": 1,
        "plan_id": plan["plan_id"],
        "revision": int(plan.get("revision", 1)),
        "goal": plan["prompt"],
        "provider": plan.get("provider", "unknown"),
        "mode": plan.get("mode", "FIXTURE"),
        "summary": plan.get("summary", ""),
        "interfaces": plan.get("interfaces", []),
        "integration_test_command": plan.get("integration_test_command", []),
        "waves": plan.get("waves", []),
        "tasks": [
            {
                "id": t["task_id"],
                "title": t["title"],
                "deps": t["deps"],
                "wave": t["wave"],
                "worker_id": t["worker_id"],
                "owned_files": t["owned_files"],
                "acceptance": t["acceptance"],
                "verification_command": t.get("verification_command", []),
            }
            for t in plan.get("tasks", [])
        ],
        "exported_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def _build_honest_fixture_plan(goal: str, project_root: Path, has_calc: bool) -> dict[str, Any]:
    """Honest offline FIXTURE plan: parallel calc verification when fixture present; NEVER operyn_note.md."""
    if has_calc:
        return {
            "summary": "Offline FIXTURE plan for disposable calc.py project (parallel baseline + doc, then verify).",
            "clarifying_questions": [],
            "interfaces": ["calc.add(a: int, b: int) -> int", "calc.multiply(a: int, b: int) -> int"],
            "integration_test_command": ["python", "-m", "unittest", "discover", "-v"],
            "tasks": [
                {
                    "id": "T1",
                    "title": "Fix add() implementation in calc.py",
                    "instructions": "Replace intentional subtraction bug (`return a - b`) with `return a + b` in calc.py.",
                    "deps": [],
                    "owned_files": ["calc.py"],
                    "acceptance_criteria": ["calc.add(2, 3) returns 5 and calc.add(-2, 5) returns 3"],
                    "verification_command": ["python", "-m", "unittest", "discover", "-v"],
                    "resource_req": {"cpu_cores": 1, "ram_mib": 128, "needs_gpu": False},
                },
                {
                    "id": "T2",
                    "title": "Capture baseline inventory & README verification note",
                    "instructions": "Record verified test contract in README.md without touching calc.py.",
                    "deps": [],
                    "owned_files": ["README.md"],
                    "acceptance_criteria": ["README.md documents calc.py contract and test command"],
                    "verification_command": [
                        "python",
                        "-c",
                        "from pathlib import Path; txt=Path('README.md').read_text(encoding='utf-8'); assert 'calc.add' in txt, 'missing contract'",
                    ],
                    "resource_req": {"cpu_cores": 1, "ram_mib": 128, "needs_gpu": False},
                },
                {
                    "id": "T3",
                    "title": "Run full unittest verification suite",
                    "instructions": "Execute unittest discover -v after T1 and T2 complete.",
                    "deps": ["T1", "T2"],
                    "owned_files": ["__verify__"],
                    "acceptance_criteria": ["python -m unittest discover -v exits 0 with zero skipped tests"],
                    "verification_command": ["python", "-m", "unittest", "discover", "-v"],
                    "resource_req": {"cpu_cores": 1, "ram_mib": 128, "needs_gpu": False},
                },
            ],
        }
    # Unknown non-fixture project in offline FIXTURE mode: honest clarification!
    has_py_tests = any(project_root.rglob("test_*.py"))
    return {
        "summary": "Offline FIXTURE mode cannot synthesize arbitrary architecture — configure a LIVE/local planner model in Settings.",
        "clarifying_questions": [
            f"No live planner model is assigned to decompose '{goal[:80]}'. Configure a provider in Settings → Model Providers or enable a local Ollama model."
        ],
        "interfaces": [],
        "integration_test_command": ["python", "-m", "unittest", "discover", "-v"] if has_py_tests else [],
        "tasks": [
            {
                "id": "T1",
                "title": "Inspect workspace & run existing tests (NOT_VERIFIED if none)",
                "instructions": "Read-only scan of project files and execute existing test suite if present. Does NOT write placeholder files.",
                "deps": [],
                "owned_files": ["__verify__"],
                "acceptance_criteria": [
                    "Existing test suite executes with real exit code, or explicitly reports NOT_VERIFIED."
                ],
                "verification_command": ["python", "-m", "unittest", "discover", "-v"] if has_py_tests else [],
                "resource_req": {"cpu_cores": 1, "ram_mib": 128, "needs_gpu": False},
            }
        ],
    }


def generate_plan(
    goal: str,
    project_root: Path,
    router: MultiRoleModelRouter,
    context_bundle: ContextBundle,
    *,
    existing_plan: dict[str, Any] | None = None,
    blocker_note: str | None = None,
    offline_mode: bool = True,
    max_attempts: int = 2,
) -> dict[str, Any]:
    """Generate and validate a DAG plan using the configured `planner` role + CCE context."""
    rp = Path(project_root).resolve()
    has_calc = (rp / "calc.py").exists() and (rp / "test_calc.py").exists()
    revision = (int(existing_plan.get("revision", 1)) + 1) if existing_plan else 1
    assign = router.assignments["planner"]

    # Honest offline FIXTURE mode when primary is FIXTURE and no live/local model is assigned
    if assign.primary_id == FIXTURE_ID and not assign.fallback_ids:
        raw = _build_honest_fixture_plan(goal, rp, has_calc)
        validated, waves = validate_plan_payload(raw)
        return {
            "ok": True,
            "mode": "FIXTURE",
            "simulated": True,
            "provider": "Local Deterministic (FIXTURE)",
            "model_id": "local-deterministic",
            "revision": revision,
            "prompt_tokens": context_bundle.scoped_tokens,
            "completion_tokens": 0,
            "est_cost_usd": 0.0,
            "waves": waves,
            **validated,
        }

    # Real model-assisted planning loop with CCE context injection + bounded repair on invalid JSON/DAG
    replan_section = ""
    if existing_plan and blocker_note:
        replan_section = (
            f"\nREPLANNING REQUEST (revision {revision}):\n"
            f"Previous plan {existing_plan.get('plan_id')} hit blocker:\n{blocker_note[:1200]}\n"
            "Produce a revised DAG fixing the blocker while preserving completed work where valid.\n"
        )

    messages: list[dict[str, Any]] = [
        {
            "role": "user",
            "content": f"GOAL:\n{goal}\n{replan_section}\n{context_bundle.prompt_block}",
        }
    ]
    total_pt, total_ct, total_cost = 0, 0, 0.0
    last_err = ""
    last_provider = ""
    last_model = ""
    for attempt in range(max(1, max_attempts)):
        routed = router.route_messages(
            "planner",
            messages,
            system_prompt=PLANNER_SYSTEM_PROMPT,
            offline_mode=offline_mode,
            max_tokens=2048,
        )
        total_pt += routed.prompt_tokens
        total_ct += routed.completion_tokens
        total_cost = round(total_cost + routed.est_cost_usd, 6)
        last_provider = routed.provider_label
        last_model = routed.model_id

        if not routed.ok:
            return {
                "ok": False,
                "mode": routed.mode,
                "simulated": False,
                "provider": routed.provider_label,
                "error_kind": routed.error_kind or "PLANNER_UNAVAILABLE",
                "error_detail": routed.error_detail,
                "revision": revision,
            }

        if routed.mode == "FIXTURE":
            # Explicit failover to FIXTURE — keep honestly labeled FIXTURE!
            raw = _build_honest_fixture_plan(goal, rp, has_calc)
            validated, waves = validate_plan_payload(raw)
            return {
                "ok": True,
                "mode": "FIXTURE",
                "simulated": True,
                "provider": routed.provider_label,
                "model_id": routed.model_id,
                "revision": revision,
                "failed_over_from": routed.failed_over_from,
                "prompt_tokens": total_pt,
                "completion_tokens": total_ct,
                "est_cost_usd": total_cost,
                "waves": waves,
                **validated,
            }

        try:
            parsed = _extract_json_object(routed.text)
            validated, waves = validate_plan_payload(parsed)
            return {
                "ok": True,
                "mode": "LIVE",
                "simulated": False,
                "provider": routed.provider_label,
                "model_id": routed.model_id,
                "revision": revision,
                "failed_over_from": routed.failed_over_from,
                "prompt_tokens": total_pt,
                "completion_tokens": total_ct,
                "est_cost_usd": total_cost,
                "waves": waves,
                **validated,
            }
        except Exception as exc:
            last_err = f"{type(exc).__name__}: {exc}"
            messages.append({"role": "assistant", "content": routed.text})
            messages.append({
                "role": "user",
                "content": f"Your JSON plan failed validation: {last_err}\nReturn ONLY the corrected JSON object.",
            })

    return {
        "ok": False,
        "mode": "FAILED",
        "simulated": False,
        "provider": last_provider,
        "model_id": last_model,
        "error_kind": "PLAN_INVALID",
        "error_detail": f"Model plan failed validation after {max_attempts} attempt(s): {last_err}",
        "revision": revision,
    }
