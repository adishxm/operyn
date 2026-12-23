#!/usr/bin/env python3
"""Executable design-stage verification suite for P006 (A1, A2, A3).

IMPORTANT: These tests perform DESIGN_STAGE_STATIC_VALIDATION only
(schema, ID uniqueness, boundary/privacy/Markdown reconciliation, negative
validator checks, and secret/path hygiene). They do NOT prove runtime
security enforcement, which is deferred to each threat's verification_phase.
"""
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
THR_ID_RE = re.compile(r"^THR-\d{2}$")
PRIV_ID_RE = re.compile(r"^PRIV-\d{2}$")
SEC_ID_RE = re.compile(r"^SEC-\d{2}$")
REQUIRED_MISUSE = {
    "prompt_injection_via_external_data",
    "secret_leakage_to_git_logs_or_prompts",
    "malicious_worker_escape_or_main_write",
}
ALLOWED_SEVERITIES = {"CRITICAL", "HIGH", "MEDIUM", "LOW"}
ALLOWED_RESIDUAL_STATUSES = {
    "OPEN_DESIGN_STAGE_PENDING_IMPLEMENTATION_AND_OWNER_REVIEW",
    "OPEN_PENDING_IMPLEMENTATION_AND_OWNER_REVIEW",
    "MITIGATED_PENDING_OWNER_ACCEPTANCE",
    "ACCEPTED_BY_OWNER",
}
ALLOWED_VERIFICATION_STAGES = {"DESIGN_AND_CONTROLLER_GATE", "RUNTIME_DEFERRED"}


def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def parse_mermaid_boundaries(md_text: str) -> set[str]:
    m = re.search(r"```mermaid\s*(.*?)```", md_text, flags=re.DOTALL)
    if not m:
        return set()
    return set(re.findall(r"\bTB-\d+\b", m.group(1)))


def parse_markdown_threat_table(md_text: str) -> dict[str, dict]:
    rows = {}
    for line in md_text.splitlines():
        if not line.startswith("| `THR-"):
            continue
        cols = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cols) < 10:
            continue
        tid = cols[0].strip("`")
        tbs = re.findall(r"\bTB-\d+\b", cols[3])
        privs = re.findall(r"\bPRIV-\d{2}\b", cols[4])
        severity = cols[5]
        sec_id = cols[7].strip("`")
        runtime_phase = cols[8].strip("`")
        owner_acc = cols[9]
        rows[tid] = {
            "boundaries": tbs,
            "privacy_ids": privs,
            "severity": severity,
            "security_acceptance_id": sec_id,
            "verification_phase": runtime_phase,
            "owner_acceptance": owner_acc,
        }
    return rows


def validate_register(
    reg: dict,
    contract: dict,
    valid_tbs: set[str],
    valid_phases: set[str],
    md_text: str | None = None,
) -> list[str]:
    errors: list[str] = []
    if reg.get("independent_review_required") is not True:
        errors.append("independent_review_required must be true")
    if reg.get("evidence_stage") != "DESIGN_STAGE_STATIC_VALIDATION":
        errors.append("evidence_stage must be DESIGN_STAGE_STATIC_VALIDATION")
    if reg.get("runtime_security_verified") is not False:
        errors.append("runtime_security_verified must be false during design stage")
    if contract.get("invariants", {}).get("risk_acceptance_requires_owner") is not True:
        errors.append("risk_acceptance_requires_owner must be true")
    if contract.get("invariants", {}).get("independent_review_cannot_be_self_approved") is not True:
        errors.append("independent_review_cannot_be_self_approved must be true")
    if contract.get("invariants", {}).get("ai_assisted_review_is_not_human_approval") is not True:
        errors.append("ai_assisted_review_is_not_human_approval must be true")
    if contract.get("invariants", {}).get("design_stage_does_not_claim_runtime_verification") is not True:
        errors.append("design_stage_does_not_claim_runtime_verification must be true")

    # Privacy requirement uniqueness & quality
    priv_entries = reg.get("privacy_requirements", [])
    if len(priv_entries) < 5:
        errors.append("expected at least 5 privacy requirements")
    seen_priv: set[str] = set()
    for pr in priv_entries:
        pid = pr.get("id", "")
        if not PRIV_ID_RE.match(pid):
            errors.append(f"invalid privacy ID format: {pid!r}")
        if pid in seen_priv:
            errors.append(f"duplicate privacy ID: {pid}")
        seen_priv.add(pid)
        if not pr.get("rule") or len(pr["rule"].strip()) < 15:
            errors.append(f"{pid}: privacy rule missing or too short")

    # Threat uniqueness, severity, status, boundaries & traceability
    threats = reg.get("threats", [])
    if len(threats) < 10:
        errors.append("expected comprehensive threat register (>=10 entries)")
    seen_thr: set[str] = set()
    seen_sec: set[str] = set()
    seen_misuse: set[str] = set()
    covered_tbs: set[str] = set()
    covered_privs: set[str] = set()

    for t in threats:
        tid = t.get("id", "")
        if not THR_ID_RE.match(tid):
            errors.append(f"invalid threat ID format: {tid!r}")
        if tid in seen_thr:
            errors.append(f"duplicate threat ID: {tid}")
        seen_thr.add(tid)

        misuse = t.get("misuse_case", "")
        if not misuse:
            errors.append(f"{tid}: missing misuse_case")
        elif misuse in seen_misuse:
            errors.append(f"{tid}: duplicate misuse_case {misuse!r}")
        seen_misuse.add(misuse)

        sec = t.get("security_acceptance_id", "")
        if not SEC_ID_RE.match(sec):
            errors.append(f"{tid}: invalid security_acceptance_id {sec!r}")
        if sec in seen_sec:
            errors.append(f"{tid}: duplicate security_acceptance_id {sec!r}")
        seen_sec.add(sec)

        sev = t.get("severity")
        if sev not in ALLOWED_SEVERITIES:
            errors.append(f"{tid}: invalid severity {sev!r}")

        status = t.get("residual_status")
        if status == "ACCEPTED_BY_AGENT":
            errors.append(f"{tid}: agent cannot self-accept residual risk")
        elif status not in ALLOWED_RESIDUAL_STATUSES:
            errors.append(f"{tid}: invalid residual_status {status!r}")
        elif status == "ACCEPTED_BY_OWNER" and reg.get("evidence_stage") == "DESIGN_STAGE_STATIC_VALIDATION":
            errors.append(f"{tid}: design-stage risk cannot already be ACCEPTED_BY_OWNER before runtime verification")

        vstage = t.get("verification_stage")
        if vstage not in ALLOWED_VERIFICATION_STAGES:
            errors.append(f"{tid}: invalid verification_stage {vstage!r}")

        boundaries = t.get("boundaries")
        if not isinstance(boundaries, list) or not boundaries:
            errors.append(f"{tid}: boundaries must be a non-empty list")
        else:
            if len(boundaries) != len(set(boundaries)):
                errors.append(f"{tid}: duplicate trust boundary in {boundaries}")
            for b in boundaries:
                if b not in valid_tbs:
                    errors.append(f"{tid}: invalid trust boundary {b!r}")
                else:
                    covered_tbs.add(b)

        priv_ids = t.get("privacy_ids")
        if not isinstance(priv_ids, list) or not priv_ids:
            errors.append(f"{tid}: privacy_ids must be a non-empty list")
        else:
            if len(priv_ids) != len(set(priv_ids)):
                errors.append(f"{tid}: duplicate privacy_id in {priv_ids}")
            for pid in priv_ids:
                if pid not in seen_priv:
                    errors.append(f"{tid}: unknown privacy_id {pid!r}")
                else:
                    covered_privs.add(pid)

        if not t.get("mitigation") or len(t["mitigation"].strip()) < 15:
            errors.append(f"{tid}: mitigation missing or vague")
        if t.get("owner_acceptance_required") is not True:
            errors.append(f"{tid}: owner_acceptance_required must be true")
        if t.get("verification_phase") not in valid_phases:
            errors.append(f"{tid}: invalid verification_phase {t.get('verification_phase')!r}")

    missing_misuse = REQUIRED_MISUSE - seen_misuse
    if missing_misuse:
        errors.append(f"missing required misuse cases: {sorted(missing_misuse)}")
    uncovered_tbs = valid_tbs - covered_tbs
    if uncovered_tbs:
        errors.append(f"trust boundaries uncovered by register: {sorted(uncovered_tbs)}")
    uncovered_privs = seen_priv - covered_privs
    if uncovered_privs:
        errors.append(f"privacy requirements uncovered by register: {sorted(uncovered_privs)}")

    # Cross-document reconciliation against Mermaid diagram & Markdown threat table
    if md_text is not None:
        mermaid_tbs = parse_mermaid_boundaries(md_text)
        missing_diagram_tbs = valid_tbs - mermaid_tbs
        if missing_diagram_tbs:
            errors.append(f"Mermaid diagram missing trust boundaries: {sorted(missing_diagram_tbs)}")
        extra_diagram_tbs = mermaid_tbs - valid_tbs
        if extra_diagram_tbs:
            errors.append(f"Mermaid diagram references unknown boundaries: {sorted(extra_diagram_tbs)}")

        md_rows = parse_markdown_threat_table(md_text)
        if set(md_rows.keys()) != seen_thr:
            errors.append(f"Markdown threat table IDs mismatch JSON: md={sorted(md_rows)} json={sorted(seen_thr)}")
        for t in threats:
            tid = t.get("id")
            if tid not in md_rows:
                continue
            row = md_rows[tid]
            if row["boundaries"] != t.get("boundaries"):
                errors.append(f"{tid}: boundary mismatch md={row['boundaries']} json={t.get('boundaries')}")
            if row["privacy_ids"] != t.get("privacy_ids"):
                errors.append(f"{tid}: privacy_ids mismatch md={row['privacy_ids']} json={t.get('privacy_ids')}")
            if row["severity"] != t.get("severity"):
                errors.append(f"{tid}: severity mismatch md={row['severity']} json={t.get('severity')}")
            if row["security_acceptance_id"] != t.get("security_acceptance_id"):
                errors.append(f"{tid}: SEC ID mismatch md={row['security_acceptance_id']} json={t.get('security_acceptance_id')}")
            if row["verification_phase"] != t.get("verification_phase"):
                errors.append(f"{tid}: verification_phase mismatch md={row['verification_phase']} json={t.get('verification_phase')}")
            if row["owner_acceptance"] != "Yes":
                errors.append(f"{tid}: Markdown table owner acceptance must be 'Yes'")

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

    def test_diagram_contract_and_stage_labeling(self):
        md = MD.read_text(encoding="utf-8")
        self.assertIn("```mermaid", md)
        for token in ("DESIGN_STAGE_STATIC_VALIDATION", "RUNTIME_SECURITY_VERIFICATION_DEFERRED", "SEC-01", "SEC-12", "PRIV-01", "PRIV-05", "TB-3"):
            self.assertIn(token, md)
        c = load_json(CONTRACT)
        self.assertEqual(c["source_phase"], "P006")
        self.assertEqual(c["status"], "PENDING_INDEPENDENT_REVIEW")
        self.assertEqual(c["evidence_stage"], "DESIGN_STAGE_STATIC_VALIDATION")
        self.assertFalse(c["runtime_security_verified"])
        for k in ("threat_register_artifact", "threat_model_artifact", "adr_artifact"):
            self.assertTrue((ROOT / c[k]).is_file())


class TestP006TraceAndReconciliationA2(unittest.TestCase):
    def test_register_reconciles_with_mermaid_and_markdown_table(self):
        valid_tbs = {tb["id"] for tb in load_json(TOPO)["trust_boundaries"]}
        valid_phases = {p["id"] for p in load_json(PHASE_INDEX)["phases"]}
        md_text = MD.read_text(encoding="utf-8")
        errs = validate_register(load_json(REG), load_json(CONTRACT), valid_tbs, valid_phases, md_text=md_text)
        self.assertEqual(errs, [], "\n".join(errs))

    def test_no_review_json_fabricated(self):
        for attempt_dir in (BRAIN / ".report/P006").glob("*Z"):
            self.assertFalse((attempt_dir / "REVIEW.json").exists(), f"Unexpected fabricated REVIEW.json in {attempt_dir}")


class TestP006NegativeAndRegressionA3(unittest.TestCase):
    def setUp(self):
        self.reg = load_json(REG)
        self.contract = load_json(CONTRACT)
        self.valid_tbs = {tb["id"] for tb in load_json(TOPO)["trust_boundaries"]}
        self.valid_phases = {p["id"] for p in load_json(PHASE_INDEX)["phases"]}
        self.md_text = MD.read_text(encoding="utf-8")

    # Preserved original negative tests
    def test_rejects_missing_prompt_injection_or_secret_leak_case(self):
        bad = copy.deepcopy(self.reg)
        bad["threats"] = [t for t in bad["threats"] if t["misuse_case"] != "prompt_injection_via_external_data"]
        errs = validate_register(bad, self.contract, self.valid_tbs, self.valid_phases)
        self.assertTrue(any("prompt_injection" in e for e in errs), errs)

    def test_rejects_agent_self_accepted_risk_and_bad_boundary(self):
        bad = copy.deepcopy(self.reg)
        bad["threats"][0]["residual_status"] = "ACCEPTED_BY_AGENT"
        bad["threats"][0]["owner_acceptance_required"] = False
        bad["threats"][0]["boundaries"] = ["TB-99"]
        errs = validate_register(bad, self.contract, self.valid_tbs, self.valid_phases)
        self.assertTrue(any("self-accept" in e for e in errs), errs)
        self.assertTrue(any("owner_acceptance_required" in e for e in errs), errs)
        self.assertTrue(any("TB-99" in e for e in errs), errs)

    # New negative tests addressing review findings
    def test_rejects_duplicate_threat_and_privacy_ids(self):
        bad = copy.deepcopy(self.reg)
        bad["threats"][1]["id"] = bad["threats"][0]["id"]
        bad["privacy_requirements"][1]["id"] = bad["privacy_requirements"][0]["id"]
        errs = validate_register(bad, self.contract, self.valid_tbs, self.valid_phases)
        self.assertTrue(any("duplicate threat ID" in e for e in errs), errs)
        self.assertTrue(any("duplicate privacy ID" in e for e in errs), errs)

    def test_rejects_invalid_severity_and_residual_status(self):
        bad = copy.deepcopy(self.reg)
        bad["threats"][0]["severity"] = "EXTREME"
        bad["threats"][1]["residual_status"] = "RESOLVED_MAGICALLY"
        bad["threats"][2]["residual_status"] = "ACCEPTED_BY_OWNER"
        errs = validate_register(bad, self.contract, self.valid_tbs, self.valid_phases)
        self.assertTrue(any("invalid severity" in e for e in errs), errs)
        self.assertTrue(any("invalid residual_status" in e for e in errs), errs)
        self.assertTrue(any("before runtime verification" in e for e in errs), errs)

    def test_rejects_uncovered_boundary_or_privacy_and_md_mismatch(self):
        bad = copy.deepcopy(self.reg)
        # Drop TB-3 from all threats in JSON -> triggers both JSON coverage & MD mismatch
        for t in bad["threats"]:
            t["boundaries"] = [b for b in t["boundaries"] if b != "TB-3"] or ["TB-1"]
        # Drop PRIV-05 from all threats
        for t in bad["threats"]:
            t["privacy_ids"] = [p for p in t["privacy_ids"] if p != "PRIV-05"] or ["PRIV-01"]
        errs = validate_register(bad, self.contract, self.valid_tbs, self.valid_phases, md_text=self.md_text)
        self.assertTrue(any("TB-3" in e and "uncovered" in e for e in errs), errs)
        self.assertTrue(any("PRIV-05" in e and "uncovered" in e for e in errs), errs)
        self.assertTrue(any("boundary mismatch" in e for e in errs), errs)

    def test_rejects_claiming_runtime_verification_in_design_stage(self):
        bad = copy.deepcopy(self.reg)
        bad["runtime_security_verified"] = True
        errs = validate_register(bad, self.contract, self.valid_tbs, self.valid_phases)
        self.assertTrue(any("runtime_security_verified" in e for e in errs), errs)

    def test_rejects_missing_tb3_in_mermaid(self):
        bad_md = re.sub(r"TB-3[^|]*", "policy gate ", self.md_text)
        # Remove TB-3 only from mermaid block
        m = re.search(r"(```mermaid\s*)(.*?)(```)", self.md_text, flags=re.DOTALL)
        assert m is not None
        stripped = m.group(1) + m.group(2).replace("TB-3", "UNLABELED") + m.group(3)
        bad_md = self.md_text[:m.start()] + stripped + self.md_text[m.end():]
        errs = validate_register(self.reg, self.contract, self.valid_tbs, self.valid_phases, md_text=bad_md)
        self.assertTrue(any("Mermaid diagram missing trust boundaries" in e and "TB-3" in e for e in errs), errs)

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
