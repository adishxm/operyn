#!/usr/bin/env python3
"""Executable verification suite for P005 (A1, A2, A3) — includes real sandboxed brain.py negative tests."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BRAIN = ROOT / ".brain"
DOC = ROOT / "docs/governance/P005-BRAIN-WORKFLOW-AND-OWNERSHIP.md"
PROC = ROOT / "docs/governance/P005-PHASE-CHANGE-PROCEDURE.json"
CONTRACT = BRAIN / ".contracts/P005-GOVERNANCE-WORKFLOW.json"
ADR = BRAIN / ".decisions/ADR-0005-P005-GOVERNANCE-AND-GATE-RULES.md"
PHASE_INDEX = BRAIN / "PHASE-INDEX.json"
REQUIRED = [
    DOC,
    PROC,
    CONTRACT,
    ADR,
    BRAIN / ".worker/P005/P005-W1.md",
    BRAIN / ".worker/P005/P005-W2.md",
    BRAIN / ".worker/P005/P005-W3.md",
    BRAIN / ".worker/P005/P005-W4.md",
    BRAIN / ".finalizer/P005/INTEGRATION.md",
]
SECRET_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")


def load_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def build_sandbox_repo(tmp: Path, review_required: bool = False) -> Path:
    """Create a minimal disposable Git repo with real brain.py and two phases (P001, P002)."""
    b = tmp / ".brain"
    (b / ".phases/P001").mkdir(parents=True)
    (b / ".phases/P002").mkdir(parents=True)
    (b / ".report/P001").mkdir(parents=True)
    (b / ".report/P002").mkdir(parents=True)
    shutil.copy2(BRAIN / "brain.py", b / "brain.py")
    (tmp / ".gitattributes").write_text("* -text\n", encoding="utf-8")
    index = {
        "schema_version": 1,
        "phases": [
            {
                "id": "P001", "number": 1, "title": "One", "stage": "S",
                "dependencies": [],
                "plan": ".phases/P001/PLAN.md",
                "acceptance": ".phases/P001/ACCEPTANCE.yaml",
                "tests": ".phases/P001/TESTS.json",
                "requires_independent_review": review_required,
            },
            {
                "id": "P002", "number": 2, "title": "Two", "stage": "S",
                "dependencies": ["P001"],
                "plan": ".phases/P002/PLAN.md",
                "acceptance": ".phases/P002/ACCEPTANCE.yaml",
                "tests": ".phases/P002/TESTS.json",
                "requires_independent_review": False,
            },
        ],
    }
    (b / "PHASE-INDEX.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    for pid in ("P001", "P002"):
        (b / f".phases/{pid}/PLAN.md").write_text(f"# {pid}\n", encoding="utf-8")
        (b / f".phases/{pid}/ACCEPTANCE.yaml").write_text(
            json.dumps({
                "schema_version": 1,
                "phase": pid,
                "criteria": [{"id": f"{pid}-A{n}", "description": "d"} for n in range(1, 5)],
                "review_required": review_required if pid == "P001" else False,
            }),
            encoding="utf-8",
        )
        (b / f".phases/{pid}/TESTS.json").write_text(
            json.dumps({"schema_version": 1, "phase": pid, "state": "UNIMPLEMENTED", "commands": []}),
            encoding="utf-8",
        )
        (b / f".phases/{pid}/STATUS.json").write_text(
            json.dumps({"phase": pid, "state": "NOT_STARTED"}), encoding="utf-8"
        )
        (b / f".report/{pid}/REPORT.md").write_text(f"# {pid}\n", encoding="utf-8")
    subprocess.run(["git", "init", "-b", "main"], cwd=tmp, check=True, capture_output=True)
    subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=tmp, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "fixture"], cwd=tmp, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "fixture@example.invalid"], cwd=tmp, check=True, capture_output=True)
    return tmp


def run_brain(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, ".brain/brain.py", *args], cwd=cwd, capture_output=True, text=True, timeout=30)


class TestP005DeliverablesA1(unittest.TestCase):
    def test_required_files_exist_lf_utf8(self):
        for p in REQUIRED:
            with self.subTest(path=str(p.relative_to(ROOT))):
                self.assertTrue(p.is_file())
                raw = p.read_bytes()
                self.assertGreater(len(raw), 40)
                self.assertNotIn(b"\r\n", raw)
                raw.decode("utf-8")

    def test_contract_procedure_and_active_contracts(self):
        proc = load_json(PROC)
        self.assertEqual(proc["phase_count"], 156)
        for rel in proc["active_contracts"]:
            self.assertTrue((ROOT / rel).is_file(), f"Missing active contract: {rel}")
        self.assertTrue((ROOT / proc["tests_schema_path"]).is_file())
        c = load_json(CONTRACT)
        self.assertEqual(c["source_phase"], "P005")
        self.assertTrue((ROOT / c["workflow_doc_artifact"]).is_file())
        self.assertTrue((ROOT / c["procedure_artifact"]).is_file())
        self.assertTrue((ROOT / c["adr_artifact"]).is_file())


class TestP005DAGAndControllerA2(unittest.TestCase):
    def test_all_156_ids_contiguous_and_dag_acyclic(self):
        data = load_json(PHASE_INDEX)
        phases = data["phases"]
        self.assertEqual(len(phases), 156)
        seen = {}
        for idx, p in enumerate(phases, 1):
            self.assertEqual(p["id"], f"P{idx:03d}")
            self.assertEqual(p["number"], idx)
            for dep in p["dependencies"]:
                self.assertIn(dep, seen, f"Forward/missing dependency {dep} in {p['id']}")
            seen[p["id"]] = p
        r = run_brain(ROOT, "validate")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("VALID: 156", r.stdout)

    def test_sandbox_rejects_empty_tests_locked_and_forged_status(self):
        with tempfile.TemporaryDirectory() as d:
            repo = build_sandbox_repo(Path(d))
            # Forged STATUS.json cannot grant PASS or unlock P002
            (repo / ".brain/.phases/P001/STATUS.json").write_text(
                json.dumps({"phase": "P001", "state": "PASS"}), encoding="utf-8"
            )
            st = run_brain(repo, "status")
            self.assertEqual(st.returncode, 0)
            self.assertIn("P001 READY", st.stdout)
            self.assertIn("P002 LOCKED", st.stdout)
            # Empty TESTS.json blocked
            c1 = run_brain(repo, "check", "P001")
            self.assertNotEqual(c1.returncode, 0)
            self.assertIn("No real tests", c1.stderr)
            # Locked P002 rejected
            c2 = run_brain(repo, "check", "P002")
            self.assertNotEqual(c2.returncode, 0)
            self.assertIn("LOCKED", c2.stderr)

    def test_sandbox_rejects_failed_test_missing_review_and_stale_plan(self):
        with tempfile.TemporaryDirectory() as d:
            repo = build_sandbox_repo(Path(d), review_required=True)
            (repo / "fail_test.py").write_text("import sys; sys.exit(1)\n", encoding="utf-8")
            (repo / ".brain/.phases/P001/TESTS.json").write_text(
                json.dumps({
                    "schema_version": 1, "phase": "P001", "state": "IMPLEMENTED",
                    "commands": [{"id": "t1", "argv": [sys.executable, "fail_test.py"], "cwd": ".", "timeout_seconds": 15, "criteria": ["P001-A1", "P001-A2", "P001-A3"]}],
                }),
                encoding="utf-8",
            )
            r_fail = run_brain(repo, "check", "P001")
            self.assertNotEqual(r_fail.returncode, 0)
            self.assertIn("FAIL", r_fail.stdout)
            # Fix test -> TEST_PASS -> REVIEW (because review_required=True)
            (repo / "pass_test.py").write_text("assert 2 + 2 == 4\n", encoding="utf-8")
            (repo / ".brain/.phases/P001/TESTS.json").write_text(
                json.dumps({
                    "schema_version": 1, "phase": "P001", "state": "IMPLEMENTED",
                    "commands": [{"id": "t1", "argv": [sys.executable, "pass_test.py"], "cwd": ".", "timeout_seconds": 15, "criteria": ["P001-A1", "P001-A2", "P001-A3"]}],
                }),
                encoding="utf-8",
            )
            r_ok = run_brain(repo, "check", "P001")
            self.assertEqual(r_ok.returncode, 0, r_ok.stderr)
            self.assertIn("P001 REVIEW", run_brain(repo, "status").stdout)
            attempts = sorted((repo / ".brain/.report/P001").glob("*Z"))
            last = attempts[-1]
            (last / "REPORT.md").write_text("# P001 factual report\n" + ("verified evidence line.\n" * 20), encoding="utf-8")
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "fixture"], cwd=repo, check=True, capture_output=True)
            sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
            # Finalize blocked without REVIEW.json
            r_fin = run_brain(repo, "finalize", "P001", "--commit", sha)
            self.assertNotEqual(r_fin.returncode, 0)
            # Mutate PLAN.md -> STALE
            (repo / ".brain/.phases/P001/PLAN.md").write_text("# P001 mutated\n", encoding="utf-8")
            self.assertIn("P001 STALE", run_brain(repo, "status").stdout)


class TestP005HygieneA3(unittest.TestCase):
    def test_no_private_keys_or_user_paths(self):
        for p in REQUIRED:
            text = p.read_text(encoding="utf-8")
            self.assertIsNone(SECRET_RE.search(text))
            self.assertNotIn("C:\\Users\\", text)

    def test_p006_requires_independent_review(self):
        phases = {p["id"]: p for p in load_json(PHASE_INDEX)["phases"]}
        self.assertTrue(phases["P006"]["requires_independent_review"])


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"SUMMARY: testsRun={result.testsRun} failures={len(result.failures)} errors={len(result.errors)} skipped={len(result.skipped)}")
    return 0 if (result.testsRun > 0 and not result.skipped and result.wasSuccessful()) else 1


if __name__ == "__main__":
    sys.exit(main())
