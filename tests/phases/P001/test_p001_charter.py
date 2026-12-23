#!/usr/bin/env python3
"""Executable verification suite for P001 (A1, A2, A3)."""
import copy
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BRAIN = ROOT / ".brain"
CHARTER = ROOT / "docs/product/P001-PRODUCT-CHARTER.md"
USE_CASES = ROOT / "docs/product/P001-USE-CASES-AND-METRICS.md"
TRACE = ROOT / "docs/product/P001-REQUIREMENTS-TRACEABILITY.json"
CONTRACT = BRAIN / ".contracts/P001-PRODUCT-SCOPE.json"
ADR = BRAIN / ".decisions/ADR-0001-P001-PRODUCT-SCOPE-BASELINE.md"
REQUIREMENTS_MD = BRAIN / "REQUIREMENTS.md"
PHASE_INDEX = BRAIN / "PHASE-INDEX.json"

SECRET_FILE_RE = re.compile(
    r"(?i)(?:^|/)(?:\.env(?:\..*)?|credentials(?:\..*)?|secrets?(?:\..*)?|.*\.(?:pem|key|pfx|p12|jks|keystore|kdbx))$"
)
PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
VAGUE_TARGETS = {"tbd", "todo", "n/a", "none", "fast", "good", "better", "soon", "maybe", "unlimited"}
REQUIRED_DELIVERABLES = [
    ROOT / ".gitignore",
    ROOT / ".gitattributes",
    CHARTER,
    USE_CASES,
    TRACE,
    CONTRACT,
    ADR,
    BRAIN / ".worker/P001/P001-W1.md",
    BRAIN / ".worker/P001/P001-W2.md",
    BRAIN / ".worker/P001/P001-W3.md",
    BRAIN / ".worker/P001/P001-W4.md",
    BRAIN / ".finalizer/P001/INTEGRATION.md",
]


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_requirement_ids(md_text: str) -> set[str]:
    return set(re.findall(r"^(R\d{2})\s+", md_text, flags=re.MULTILINE))


def validate_traceability(trace: dict, contract: dict, expected_reqs: set[str], valid_phases: set[str]) -> list[str]:
    errors: list[str] = []
    if trace.get("founder") != "Aditya Kumar Sharma":
        errors.append("founder must preserve full name 'Aditya Kumar Sharma'")
    if trace.get("historical_name") != "Forge":
        errors.append("historical_name must be 'Forge'")
    if trace.get("historical_prototype_status") != "REPORTED_NOT_INDEPENDENTLY_AUDITED":
        errors.append("Forge prototype status must explicitly remain unaudited")
    if trace.get("intended_remote_status") != "UNVERIFIED_EXISTENCE_ACCESS_AND_VISIBILITY":
        errors.append("intended remote status must explicitly remain unverified")
    if trace.get("mandatory_separate_web_app") is not False:
        errors.append("mandatory_separate_web_app must be false")
    if trace.get("contradictions"):
        errors.append(f"contradictions must be empty, found: {trace.get('contradictions')}")

    hw = trace.get("hardware_baseline", {})
    if hw.get("user_reported_unmeasured") is not True:
        errors.append("hardware_baseline.user_reported_unmeasured must be true")

    personas = {p["id"] for p in trace.get("personas", []) if p.get("id")}
    use_cases = {u["id"]: u for u in trace.get("use_cases", []) if u.get("id")}
    metrics = {m["id"]: m for m in trace.get("metrics", []) if m.get("id")}
    reqs = {r["id"]: r for r in trace.get("requirements", []) if r.get("id")}

    if not personas:
        errors.append("personas list cannot be empty")
    if not use_cases:
        errors.append("use_cases list cannot be empty")
    if not metrics:
        errors.append("metrics list cannot be empty")

    if set(reqs.keys()) != expected_reqs:
        errors.append(f"requirement ID mismatch: got {sorted(reqs.keys())}, expected {sorted(expected_reqs)}")

    allowed_postures = {
        "FEASIBLE_STANDARD",
        "CONSTRAINED_BY_HARDWARE_OR_QUOTA",
        "SPIKE_REQUIRED",
        "POLICY_GATED",
    }

    for rid, req in reqs.items():
        if req.get("feasibility_posture") not in allowed_postures:
            errors.append(f"{rid}: invalid feasibility_posture {req.get('feasibility_posture')!r}")
        if not req.get("boundary_note"):
            errors.append(f"{rid}: missing boundary_note")
        for pid in req.get("persona_ids", []):
            if pid not in personas:
                errors.append(f"{rid}: unknown persona {pid}")
        if not req.get("persona_ids"):
            errors.append(f"{rid}: must map to at least one persona")
        for uid in req.get("use_case_ids", []):
            if uid not in use_cases:
                errors.append(f"{rid}: unknown use case {uid}")
            elif rid not in use_cases[uid].get("requirement_ids", []):
                errors.append(f"{rid}: use case {uid} missing reverse link to {rid}")
        if not req.get("use_case_ids"):
            errors.append(f"{rid}: must map to at least one use case")
        for mid in req.get("metric_ids", []):
            if mid not in metrics:
                errors.append(f"{rid}: unknown metric {mid}")
            elif rid not in metrics[mid].get("requirement_ids", []):
                errors.append(f"{rid}: metric {mid} missing reverse link to {rid}")
        if not req.get("metric_ids"):
            errors.append(f"{rid}: must map to at least one metric")
        if not req.get("phase_refs"):
            errors.append(f"{rid}: must map to at least one phase")
        for ph in req.get("phase_refs", []):
            if ph not in valid_phases:
                errors.append(f"{rid}: unknown phase {ph}")

    for uid, uc in use_cases.items():
        for pid in uc.get("personas", []):
            if pid not in personas:
                errors.append(f"{uid}: unknown persona {pid}")
        for rid in uc.get("requirement_ids", []):
            if rid not in reqs:
                errors.append(f"{uid}: unknown requirement {rid}")
            elif uid not in reqs[rid].get("use_case_ids", []):
                errors.append(f"{uid}: requirement {rid} missing reverse link to {uid}")
        for ph in uc.get("phase_refs", []):
            if ph not in valid_phases:
                errors.append(f"{uid}: unknown phase {ph}")

    for mid, metric in metrics.items():
        target = str(metric.get("target", "")).strip()
        method = str(metric.get("measurement_method", "")).strip()
        unit = str(metric.get("unit", "")).strip()
        if not target or target.lower() in VAGUE_TARGETS:
            errors.append(f"{mid}: unmeasurable or empty target {target!r}")
        if len(method) < 12:
            errors.append(f"{mid}: measurement_method too vague: {method!r}")
        if not unit:
            errors.append(f"{mid}: missing unit")
        if metric.get("verification_phase") not in valid_phases:
            errors.append(f"{mid}: invalid verification_phase {metric.get('verification_phase')!r}")
        for rid in metric.get("requirement_ids", []):
            if rid not in reqs:
                errors.append(f"{mid}: unknown requirement {rid}")

    if set(trace.get("excluded_claims", [])) != set(contract.get("forbidden_claims", [])):
        errors.append("excluded_claims must match contract forbidden_claims")

    if not contract.get("invariants", {}).get("device_sharing_requires_separate_owner_consent"):
        errors.append("contract must enforce separate device sharing consent")
    if contract.get("invariants", {}).get("independent_review_cannot_be_self_approved") is not True:
        errors.append("contract must forbid self-approved independent review")

    return errors


class TestP001DeliverablesA1(unittest.TestCase):
    """P001-A1: Deliverables exist, are complete, UTF-8 LF, and reproducible."""

    def test_required_files_exist_nonempty_and_lf(self):
        for path in REQUIRED_DELIVERABLES:
            with self.subTest(path=str(path.relative_to(ROOT))):
                self.assertTrue(path.is_file(), f"Missing deliverable: {path}")
                raw = path.read_bytes()
                self.assertGreater(len(raw), 50, f"Deliverable unexpectedly small: {path}")
                self.assertNotIn(b"\r\n", raw, f"CRLF detected in {path}; LF required for verify_tree")
                raw.decode("utf-8")

    def test_charter_preserves_founder_hardware_and_rollback(self):
        text = CHARTER.read_text(encoding="utf-8")
        for token in [
            "Aditya Kumar Sharma",
            "Forge",
            "not independently audited",
            "adishxm/operyn",
            "Baymax",
            "RTX 4050",
            "USER_REPORTED_UNMEASURED",
            "git revert",
            "not an MVP promise",
        ]:
            with self.subTest(token=token):
                self.assertIn(token, text)

    def test_contract_and_adr_cross_references_resolve(self):
        contract = load_json(CONTRACT)
        self.assertEqual(contract["source_phase"], "P001")
        self.assertFalse(contract["secrets_allowed"])
        for key in ("traceability_artifact", "charter_artifact", "use_cases_artifact"):
            self.assertTrue((ROOT / contract[key]).is_file(), f"Contract ref missing: {contract[key]}")
        adr_text = ADR.read_text(encoding="utf-8")
        for section in ("## Context", "## Decision", "## Alternatives Considered", "## Consequences & Rollback"):
            self.assertIn(section, adr_text)


class TestP001TraceabilityA2(unittest.TestCase):
    """P001-A2: Vision vs requirements, no contradictions, measurable targets, no invented feasibility."""

    def setUp(self):
        self.trace = load_json(TRACE)
        self.contract = load_json(CONTRACT)
        self.expected_reqs = parse_requirement_ids(REQUIREMENTS_MD.read_text(encoding="utf-8"))
        self.valid_phases = {p["id"] for p in load_json(PHASE_INDEX)["phases"]}

    def test_traceability_matrix_is_complete_and_consistent(self):
        self.assertEqual(len(self.expected_reqs), 15)
        self.assertEqual(len(self.valid_phases), 156)
        errors = validate_traceability(self.trace, self.contract, self.expected_reqs, self.valid_phases)
        self.assertEqual(errors, [], "\n".join(errors))

    def test_documents_mention_all_requirements_use_cases_and_metrics(self):
        uc_doc = USE_CASES.read_text(encoding="utf-8")
        for rid in sorted(self.expected_reqs):
            self.assertIn(rid, uc_doc, f"{rid} missing from use cases & metrics doc")
        for uc in self.trace["use_cases"]:
            self.assertIn(uc["id"], uc_doc)
        for metric in self.trace["metrics"]:
            self.assertIn(metric["id"], uc_doc)

    def test_no_positive_forbidden_claims_in_charter_or_adr(self):
        negation_markers = ("no ", "not ", "never ", "without ", "excludes", "forbidden", "zero ", "0 ")
        forbidden_phrases = [
            "unlimited tokens",
            "fused vram",
            "fuses gpus",
            "gpu is an os",
            "bypass captcha",
            "bypass mfa",
            "train a frontier model",
        ]
        for doc in (CHARTER, USE_CASES, ADR):
            for lineno, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
                low = line.lower()
                for phrase in forbidden_phrases:
                    if phrase in low:
                        self.assertTrue(
                            any(m in low for m in negation_markers),
                            f"Potential ungrounded claim {phrase!r} at {doc.name}:{lineno}: {line}",
                        )


class TestP001NegativeAndRegressionA3(unittest.TestCase):
    """P001-A3: Negative/adversarial cases, secret hygiene, and governance regression."""

    def setUp(self):
        self.trace = load_json(TRACE)
        self.contract = load_json(CONTRACT)
        self.expected_reqs = parse_requirement_ids(REQUIREMENTS_MD.read_text(encoding="utf-8"))
        self.valid_phases = {p["id"] for p in load_json(PHASE_INDEX)["phases"]}

    def test_validator_rejects_missing_requirement(self):
        bad = copy.deepcopy(self.trace)
        bad["requirements"] = [r for r in bad["requirements"] if r["id"] != "R15"]
        errors = validate_traceability(bad, self.contract, self.expected_reqs, self.valid_phases)
        self.assertTrue(any("mismatch" in e for e in errors), errors)

    def test_validator_rejects_contradictory_scope(self):
        bad = copy.deepcopy(self.trace)
        bad["contradictions"] = ["R01 conflicts with mandatory web app"]
        errors = validate_traceability(bad, self.contract, self.expected_reqs, self.valid_phases)
        self.assertTrue(any("contradictions" in e for e in errors), errors)

    def test_validator_rejects_unmeasurable_metric(self):
        bad = copy.deepcopy(self.trace)
        bad["metrics"][0]["target"] = "TBD"
        errors = validate_traceability(bad, self.contract, self.expected_reqs, self.valid_phases)
        self.assertTrue(any("unmeasurable" in e for e in errors), errors)

    def test_validator_rejects_invented_feasibility_and_web_app_drift(self):
        bad = copy.deepcopy(self.trace)
        bad["hardware_baseline"]["user_reported_unmeasured"] = False
        bad["mandatory_separate_web_app"] = True
        errors = validate_traceability(bad, self.contract, self.expected_reqs, self.valid_phases)
        self.assertTrue(any("user_reported_unmeasured" in e for e in errors), errors)
        self.assertTrue(any("mandatory_separate_web_app" in e for e in errors), errors)

    def test_validator_rejects_unknown_phase_and_broken_reverse_link(self):
        bad = copy.deepcopy(self.trace)
        bad["requirements"][0]["phase_refs"].append("P999")
        bad["use_cases"][0]["requirement_ids"] = [r for r in bad["use_cases"][0]["requirement_ids"] if r != "R01"]
        errors = validate_traceability(bad, self.contract, self.expected_reqs, self.valid_phases)
        self.assertTrue(any("P999" in e for e in errors), errors)
        self.assertTrue(any("reverse link" in e for e in errors), errors)

    def test_no_secret_files_or_private_keys_in_deliverables(self):
        proc = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        for rel in proc.stdout.splitlines():
            self.assertIsNone(SECRET_FILE_RE.search(rel), f"Secret-like filename exposed: {rel}")
        for path in REQUIRED_DELIVERABLES:
            text = path.read_text(encoding="utf-8")
            self.assertIsNone(PRIVATE_KEY_RE.search(text), f"Private key material in {path}")

    def test_brain_controller_validate_regression(self):
        proc = subprocess.run(
            [sys.executable, ".brain/brain.py", "validate"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
            shell=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("VALID: 156", proc.stdout)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    print(
        f"SUMMARY: testsRun={result.testsRun} failures={len(result.failures)} "
        f"errors={len(result.errors)} skipped={len(result.skipped)}"
    )
    if result.testsRun == 0 or result.skipped or not result.wasSuccessful():
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
