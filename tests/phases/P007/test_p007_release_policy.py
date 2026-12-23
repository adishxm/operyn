#!/usr/bin/env python3
"""Executable design-stage verification suite for P007 (A1, A2, A3)."""
import copy
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BRAIN = ROOT / ".brain"
POLICY = ROOT / "docs/governance/P007-TEST-STRATEGY-AND-RELEASE-POLICY.md"
MATRIX = ROOT / "docs/governance/P007-RELEASE-AND-TEST-MATRIX.json"
TEMPLATE = ROOT / "docs/governance/P007-EVIDENCE-TEMPLATE.md"
CONTRACT = BRAIN / ".contracts/P007-RELEASE-EVIDENCE-STANDARD.json"
ADR = BRAIN / ".decisions/ADR-0007-P007-RELEASE-AND-EVIDENCE-STANDARDS.md"
THREAT_REG = ROOT / "docs/security/P006-THREAT-REGISTER.json"
REQ_TRACE = ROOT / "docs/product/P001-REQUIREMENTS-TRACEABILITY.json"
PHASE_INDEX = BRAIN / "PHASE-INDEX.json"

REQUIRED = [
    POLICY,
    MATRIX,
    TEMPLATE,
    CONTRACT,
    ADR,
    BRAIN / ".worker/P007/P007-W1.md",
    BRAIN / ".worker/P007/P007-W2.md",
    BRAIN / ".worker/P007/P007-W3.md",
    BRAIN / ".worker/P007/P007-W4.md",
    BRAIN / ".finalizer/P007/INTEGRATION.md",
]
HIGH_RISK_REQS = {"R02", "R04", "R05", "R06", "R08", "R09", "R10", "R11", "R12", "R14", "R15"}
SECRET_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")


def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def validate_matrix(matrix: dict, valid_reqs: set[str], valid_secs: set[str], valid_phases: set[str]) -> list[str]:
    errors = []
    if matrix.get("independent_review_required") is not True:
        errors.append("independent_review_required must be true")
    layers = set(matrix.get("test_layers", []))
    if len(layers) < 5:
        errors.append("expected >=5 test layers")
    no_go = matrix.get("no_go_criteria", [])
    if len(no_go) < 5:
        errors.append("expected >=5 no_go_criteria")
    prov = matrix.get("provenance_requirements", {})
    if prov.get("exact_byte_git_attributes") != "* -text":
        errors.append("exact_byte_git_attributes must match repo '* -text'")
    if prov.get("immutable_attempt_evidence") is not True or prov.get("separate_finalized_receipt_commit") is not True:
        errors.append("provenance must enforce immutable evidence and separate receipt commit")

    seen_reqs = set()
    covered_secs = set()
    for m in matrix.get("high_risk_mappings", []):
        rid = m.get("requirement_id")
        if rid not in valid_reqs:
            errors.append(f"unknown requirement_id {rid!r}")
        if rid in seen_reqs:
            errors.append(f"duplicate mapping for {rid}")
        seen_reqs.add(rid)
        if not m.get("positive_test") or len(m["positive_test"]) < 15:
            errors.append(f"{rid}: missing/vague positive_test")
        if not m.get("negative_test") or len(m["negative_test"]) < 15:
            errors.append(f"{rid}: missing/vague negative_test")
        for layer in m.get("layers", []):
            if layer not in layers:
                errors.append(f"{rid}: unknown test layer {layer!r}")
        if not m.get("layers"):
            errors.append(f"{rid}: must specify at least one test layer")
        if m.get("verification_phase") not in valid_phases:
            errors.append(f"{rid}: invalid verification_phase {m.get('verification_phase')!r}")
        for sec in m.get("sec_ids", []):
            if sec not in valid_secs:
                errors.append(f"{rid}: unknown sec_id {sec!r}")
            else:
                covered_secs.add(sec)

    missing_reqs = HIGH_RISK_REQS - seen_reqs
    if missing_reqs:
        errors.append(f"missing high-risk requirements: {sorted(missing_reqs)}")
    missing_secs = valid_secs - covered_secs
    if missing_secs:
        errors.append(f"uncovered P006 security acceptance IDs: {sorted(missing_secs)}")
    return errors


class TestP007DeliverablesA1(unittest.TestCase):
    def test_required_files_exist_lf_utf8(self):
        for p in REQUIRED:
            with self.subTest(path=str(p.relative_to(ROOT))):
                self.assertTrue(p.is_file())
                raw = p.read_bytes()
                self.assertGreater(len(raw), 40)
                self.assertNotIn(b"\r\n", raw)
                raw.decode("utf-8")

    def test_policy_template_contract_and_adr(self):
        pol = POLICY.read_text(encoding="utf-8")
        for tok in ("```mermaid", "No-Go criteria", "Rollback flow", "L1-STATIC", "L7-UI-SMOKE", "FINALIZED.json"):
            self.assertIn(tok, pol)
        tpl = TEMPLATE.read_text(encoding="utf-8")
        for tok in ("Plan key", "Manifest file count", "Semantic Acceptance Results", "Repair cycles", "Rollback / recovery"):
            self.assertIn(tok, tpl)
        c = load_json(CONTRACT)
        self.assertEqual(c["source_phase"], "P007")
        self.assertEqual(c["status"], "PENDING_INDEPENDENT_REVIEW")
        for k in ("policy_artifact", "matrix_artifact", "template_artifact", "adr_artifact"):
            self.assertTrue((ROOT / c[k]).is_file())


class TestP007TraceabilityA2(unittest.TestCase):
    def test_matrix_covers_high_risk_reqs_and_all_p006_sec_ids(self):
        valid_reqs = {r["id"] for r in load_json(REQ_TRACE)["requirements"]}
        valid_secs = {t["security_acceptance_id"] for t in load_json(THREAT_REG)["threats"]}
        valid_phases = {p["id"] for p in load_json(PHASE_INDEX)["phases"]}
        errs = validate_matrix(load_json(MATRIX), valid_reqs, valid_secs, valid_phases)
        self.assertEqual(errs, [], "\n".join(errs))

    def test_no_review_json_fabricated(self):
        if not (BRAIN / ".report/P007/FINALIZED.json").exists():
            for d in (BRAIN / ".report/P007").glob("*Z"):
                self.assertFalse((d / "REVIEW.json").exists())


class TestP007NegativeAndRegressionA3(unittest.TestCase):
    def setUp(self):
        self.matrix = load_json(MATRIX)
        self.valid_reqs = {r["id"] for r in load_json(REQ_TRACE)["requirements"]}
        self.valid_secs = {t["security_acceptance_id"] for t in load_json(THREAT_REG)["threats"]}
        self.valid_phases = {p["id"] for p in load_json(PHASE_INDEX)["phases"]}

    def test_rejects_missing_high_risk_req_and_missing_negative_test(self):
        bad = copy.deepcopy(self.matrix)
        bad["high_risk_mappings"] = [m for m in bad["high_risk_mappings"] if m["requirement_id"] != "R08"]
        bad["high_risk_mappings"][0]["negative_test"] = ""
        errs = validate_matrix(bad, self.valid_reqs, self.valid_secs, self.valid_phases)
        self.assertTrue(any("R08" in e for e in errs), errs)
        self.assertTrue(any("negative_test" in e for e in errs), errs)

    def test_rejects_uncovered_sec_id_and_bad_provenance(self):
        bad = copy.deepcopy(self.matrix)
        for m in bad["high_risk_mappings"]:
            m["sec_ids"] = [s for s in m["sec_ids"] if s != "SEC-01"]
        bad["provenance_requirements"]["exact_byte_git_attributes"] = "auto"
        errs = validate_matrix(bad, self.valid_reqs, self.valid_secs, self.valid_phases)
        self.assertTrue(any("SEC-01" in e for e in errs), errs)
        self.assertTrue(any("exact_byte_git_attributes" in e for e in errs), errs)

    def test_no_private_keys_or_user_paths(self):
        for p in REQUIRED:
            text = p.read_text(encoding="utf-8")
            self.assertIsNone(SECRET_RE.search(text))
            self.assertNotIn("C:\\Users\\", text)

    def test_p006_register_and_reconciliation_regression(self):
        # Import and invoke P006 validator directly without modifying P006's finalized test file
        # (which asserted absence of REVIEW.json prior to P006 finalization).
        p006_dir = str(ROOT / "tests/phases/P006")
        if p006_dir not in sys.path:
            sys.path.insert(0, p006_dir)
        import test_p006_threat_model as p006
        valid_tbs = {tb["id"] for tb in load_json(p006.TOPO)["trust_boundaries"]}
        valid_phases = {p["id"] for p in load_json(PHASE_INDEX)["phases"]}
        errs = p006.validate_register(
            load_json(p006.REG),
            load_json(p006.CONTRACT),
            valid_tbs,
            valid_phases,
            md_text=p006.MD.read_text(encoding="utf-8"),
        )
        self.assertEqual(errs, [], "\n".join(errs))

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
