"""Operyn Elite real autonomous execution engine.

Modules:
  - evidence: Cryptographic evidence binding, source tree hashing, stale/NOT_VERIFIED rejection
  - context_engine: Live CCE retrieval, compaction, secret filtering & measured token telemetry
  - tool_protocol: Sandboxed, ownership-enforced worker tools (read/write/edit/search/run_command)
  - worktree: Real isolated git worktrees & conflict-safe integration branches
  - planner_engine: Model-assisted structured DAG planner with validation & dynamic replanning
  - parallel_runner: Concurrent wave scheduler (56-bhog biryani) + real Finalizer repair loop
"""
from __future__ import annotations
