#!/usr/bin/env python3
"""Executable verification suite for P006 (A1, A2, A3)."""
import copy
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BRAIN = ROOT / ".brain"
MD = ROOT / "docs/security/P006-THREAT-MODEL-AND-PRIVACY.md"
REG = ROOT / "docs/security/P006-THREAT-REGISTER.json"
CONTRACT = BRAIN / ".contracts/P006-SECURITY-BASELINE.json"
ADR = BRAIN / ".decisions/ADR-0006-P006-THREAT-MODEL-AND-PRIVACY-POSTURE.md"
TOPO = ROOT / "docs/architecture/P004-COMPONENT-TOPOLOGY.json"
PHASE_INDEX = BRAIN / "PHASE-INDEX.json"
REQUIRED = [
    MD,
    REG,
    CONTRACT,
    ADR,
    BRAIN / ".worker/P006/P006-W1.md",
    BRAIN / ".worker/P006/P006-W2.md",
    BRAIN / ".worker/P006/P006-W3.md",
    BRAIN / ".worker/P006/P006-W4.md",
    BRAIN / ".finalizer/P006/INTEGRATION.md",
]
SECRET_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
REQUIRED_MISUSE = {
    "prompt_injection_via_external_data",
    "secret_leakage_to_git_logs_or_prompts",
    "malicious_worker_escape_or_main_write",
}


def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def validate_register(reg: dict, contract: dict, valid_tbs: set[str], valid_phases: set[str]) -> list[str]:
    errors = []
    if reg.get("independent_review_required") is not True:
        errors.append("independent_review_required must be true")
    if contract.get("invariants", {}).get("risk_acceptance_requires_owner") is not True:
        errors.append("risk_acceptance_requires_owner must be true")
    if contract.get("invariants", {}).get("independent_review_cannot_be_self_approved") is not True:
        errors.append("independent_review_cannot_be_self_approved must be true")
    threats = reg.get("threats", [])
    if len(threats) < 10:
        errors.append("expected comprehensive threat register (>=10 entries)")
    seen_misuse = set()
    seen_sec = set()
    for t in threats:
        tid = t.get("id", "?")
        seen_misuse.add(t.get("misuse_case"))
        sec = t.get("security_acceptance_id")
        if not sec or sec in seen_sec:
            errors.append(f"{tid}: missing or duplicate security_acceptance_id {sec!r}")
        seen_sec.add(sec)
        if t.get("boundary") not in valid_tbs:
            errors.append(f"{tid}: invalid trust boundary {t.get('boundary')!r}")
        if not t.get("mitigation") or len(t["mitigation"]) < 15:
            errors.append(f"{tid}: mitigation missing or vague")
        if t.get("owner_acceptance_required") is not True:
            errors.append(f"{tid}: owner_acceptance_required must be true")
        if t.get("verification_phase") not in valid_phases:
            errors.append(f"{tid}: invalid verification_phase {t.get('verification_phase')!r}")
        if t.get("residual_status") == "ACCEPTED_BY_AGENT":
            errors.append(f"{tid}: agent cannot self-accept residual risk")
    missing_misuse = REQUIRED_MISUSE - seen_misuse
    if missing_misuse:
        errors.append(f"missing required misuse cases: {sorted(missing_misuse)}")
    if len(reg.get("privacy_requirements", [])) < 5:
        errors.append("expected at least 5 privacy requirements")
    return errors


class TestP006DeliverablesA1(unittest.TestCase):
    def test_required_files_exist_lf_utf8(self):
        for p in REQUIRED:
            with self.subTest(path=str(p.relative_to(ROOT))):
                self.assertTrue(p.is_file())
                raw = p.read_bytes()
                self.assertGreater(len(raw), 40)
                self.assertNotIn(b"\r\n", raw)
                raw.decode("utf-8")

    def test_diagram_contract_and_adr(self):
        md = MD.read_text(encoding="utf-8")
        self.assertIn("```mermaid", md)
        for sec in ("SEC-01", "SEC-02", "SEC-03", "SEC-12", "PRIV-01"):
            self.assertIn(sec, md)
        c = load_json(CONTRACT)
        self.assertEqual(c["source_phase"], "P006")
        self.assertEqual(c["status"], "PENDING_INDEPENDENT_REVIEW")
        for k in ("threat_register_artifact", "threat_model_artifact", "adr_artifact"):
            self.assertTrue((ROOT / c[k]).is_file())


class TestP006TraceAndOwnershipA2(unittest.TestCase):
    def test_threat_register_traces_misuse_and_owner_acceptance(self):
        valid_tbs = {tb["id"] for tb in load_json(TOPO)["trust_boundaries"]}
        valid_phases = {p["id"] for p in load_json(PHASE_INDEX)["phases"]}
        errs = validate_register(load_json(REG), load_json(CONTRACT), valid_tbs, valid_phases)
        self.assertEqual(errs, [], "\n".join(errs))


class TestP006NegativeAndRegressionA3(unittest.TestCase):
    def setUp(self):
        self.reg = load_json(REG)
        self.contract = load_json(CONTRACT)
        self.valid_tbs = {tb["id"] for tb in load_json(TOPO)["trust_boundaries"]}
        self.valid_phases = {p["id"] for p in load_json(PHASE_INDEX)["phases"]}

    def test_rejects_missing_prompt_injection_or_secret_leak_case(self):
        bad = copy.deepcopy(self.reg)
        bad["threats"] = [t for t in bad["threats"] if t["misuse_case"] != "prompt_injection_via_external_data"]
        errs = validate_register(bad, self.contract, self.valid_tbs, self.valid_phases)
        self.assertTrue(any("prompt_injection" in e for e in errs), errs)

    def test_rejects_agent_self_accepted_risk_and_bad_boundary(self):
        bad = copy.deepcopy(self.reg)
        bad["threats"][0]["residual_status"] = "ACCEPTED_BY_AGENT"
        bad["threats"][0]["owner_acceptance_required"] = False
        bad["threats"][0]["boundary"] = "TB-99"
        errs = validate_register(bad, self.contract, self.valid_tbs, self.valid_phases)
        self.assertTrue(any("self-accept" in e for e in errs), errs)
        self.assertTrue(any("owner_acceptance_required" in e for e in errs), errs)
        self.assertTrue(any("TB-99" in e for e in errs), errs)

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
