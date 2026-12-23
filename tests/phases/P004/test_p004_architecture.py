#!/usr/bin/env python3
"""Executable verification suite for P004 (A1, A2, A3)."""
import copy
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BRAIN = ROOT / ".brain"
ARCH_MD = ROOT / "docs/architecture/P004-ARCHITECTURE-AND-TRUST-BOUNDARIES.md"
TOPO = ROOT / "docs/architecture/P004-COMPONENT-TOPOLOGY.json"
CONTRACT = BRAIN / ".contracts/P004-ARCHITECTURE-BOUNDARIES.json"
ADR = BRAIN / ".decisions/ADR-0004-P004-DESKTOP-STACK-AND-MODULAR-MONOLITH.md"
REQUIRED = [
    ARCH_MD,
    TOPO,
    CONTRACT,
    ADR,
    BRAIN / ".worker/P004/P004-W1.md",
    BRAIN / ".worker/P004/P004-W2.md",
    BRAIN / ".worker/P004/P004-W3.md",
    BRAIN / ".worker/P004/P004-W4.md",
    BRAIN / ".finalizer/P004/INTEGRATION.md",
]
SECRET_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")


def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def validate_topology(topo: dict) -> list[str]:
    errors = []
    if topo.get("mandatory_separate_web_app") is not False:
        errors.append("mandatory_separate_web_app must be false")
    if topo.get("cpu_only_path_supported") is not True:
        errors.append("cpu_only_path_supported must be true")
    comp_ids = {c["id"] for c in topo.get("components", [])}
    tb_ids = {tb["id"] for tb in topo.get("trust_boundaries", [])}
    if not comp_ids or not tb_ids:
        return ["components and trust_boundaries must be non-empty"]
    allowed = {(a, b) for a, b in topo.get("allowed_edges", [])}
    forbidden = {(a, b) for a, b in topo.get("forbidden_bypass_edges", [])}
    for a, b in allowed | forbidden:
        if a not in comp_ids or b not in comp_ids:
            errors.append(f"edge references unknown component: {a}->{b}")
    overlap = allowed & forbidden
    if overlap:
        errors.append(f"forbidden bypass edge present in allowed_edges: {sorted(overlap)}")
    for tb in topo.get("trust_boundaries", []):
        if tb["from"] not in comp_ids or tb["to"] not in comp_ids:
            errors.append(f"trust boundary {tb['id']} references unknown component")
    trace = topo.get("representative_trace", [])
    if len(trace) < 5:
        errors.append("representative_trace too short")
    for idx, step in enumerate(trace, 1):
        if step.get("step") != idx:
            errors.append(f"trace step numbering mismatch at {idx}")
        pair = (step.get("from"), step.get("to"))
        if pair not in allowed:
            errors.append(f"trace step {idx} uses disallowed edge {pair}")
        if pair in forbidden:
            errors.append(f"trace step {idx} violates forbidden edge {pair}")
        if step.get("boundary") is not None and step["boundary"] not in tb_ids:
            errors.append(f"trace step {idx} references unknown boundary {step['boundary']}")
    return errors


class TestP004DeliverablesA1(unittest.TestCase):
    def test_required_files_exist_lf_utf8(self):
        for p in REQUIRED:
            with self.subTest(path=str(p.relative_to(ROOT))):
                self.assertTrue(p.is_file())
                raw = p.read_bytes()
                self.assertGreater(len(raw), 40)
                self.assertNotIn(b"\r\n", raw)
                raw.decode("utf-8")

    def test_diagram_contract_and_adr(self):
        md = ARCH_MD.read_text(encoding="utf-8")
        self.assertIn("```mermaid", md)
        for tb in ("TB-1", "TB-2", "TB-3", "TB-4", "TB-5", "TB-6", "TB-7"):
            self.assertIn(tb, md)
        c = load_json(CONTRACT)
        self.assertEqual(c["source_phase"], "P004")
        for k in ("topology_artifact", "document_artifact", "adr_artifact"):
            self.assertTrue((ROOT / c[k]).is_file())
        adr = ADR.read_text(encoding="utf-8")
        for s in ("Tauri 2", "SQLite", "Electron", "Alternatives Considered", "Rollback"):
            self.assertIn(s, adr)


class TestP004TraceAndBoundariesA2(unittest.TestCase):
    def test_topology_and_end_to_end_trace_valid(self):
        errs = validate_topology(load_json(TOPO))
        self.assertEqual(errs, [], "\n".join(errs))


class TestP004NegativeAndRegressionA3(unittest.TestCase):
    def setUp(self):
        self.topo = load_json(TOPO)

    def test_rejects_forbidden_bypass_edge_in_allowed(self):
        bad = copy.deepcopy(self.topo)
        bad["allowed_edges"].append(["external_input", "kernel_policy"])
        errs = validate_topology(bad)
        self.assertTrue(any("forbidden bypass edge" in e for e in errs), errs)

    def test_rejects_trace_step_violating_boundary(self):
        bad = copy.deepcopy(self.topo)
        bad["representative_trace"][0]["from"] = "mesh_peer"
        bad["representative_trace"][0]["to"] = "secret_vault"
        errs = validate_topology(bad)
        self.assertTrue(any("disallowed" in e or "forbidden" in e for e in errs), errs)

    def test_rejects_unknown_component_and_web_app_drift(self):
        bad = copy.deepcopy(self.topo)
        bad["mandatory_separate_web_app"] = True
        bad["allowed_edges"].append(["ghost_node", "desktop_ui"])
        errs = validate_topology(bad)
        self.assertTrue(any("mandatory_separate_web_app" in e for e in errs), errs)
        self.assertTrue(any("ghost_node" in e for e in errs), errs)

    def test_no_private_keys_or_user_paths(self):
        for p in REQUIRED:
            text = p.read_text(encoding="utf-8")
            self.assertIsNone(SECRET_RE.search(text))
            self.assertNotIn("C:\\Users\\", text)

    def test_brain_validate_regression(self):
        r = subprocess.run([sys.executable, ".brain/brain.py", "validate"], cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("VALID: 156", r.stdout)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"SUMMARY: testsRun={result.testsRun} failures={len(result.failures)} errors={len(result.errors)} skipped={len(result.skipped)}")
    return 0 if (result.testsRun > 0 and not result.skipped and result.wasSuccessful()) else 1


if __name__ == "__main__":
    sys.exit(main())
