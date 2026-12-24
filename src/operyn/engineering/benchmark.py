"""P072 parallel-builder vs single-agent measured wall-clock & simulated token benchmark."""
from __future__ import annotations
import concurrent.futures, time

def _unit_task(payload: str) -> int:
    time.sleep(0.01)
    return len(payload) // 4 + 10

def run_benchmark(tasks: list[str]) -> dict:
    t0 = time.perf_counter()
    seq_tokens = sum(_unit_task(t) for t in tasks)
    seq_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    t1 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, max(1, len(tasks)))) as ex:
        par_tokens = sum(ex.map(_unit_task, tasks))
    par_ms = round((time.perf_counter() - t1) * 1000.0, 2)
    return {
        "task_count": len(tasks),
        "sequential_ms": seq_ms,
        "parallel_ms": par_ms,
        "sequential_sim_tokens": seq_tokens,
        "parallel_sim_tokens": par_tokens,
        "token_savings_claimed": False,
        "note": "Real LLM aggregate token savings require live multi-provider benchmarks.",
    }
