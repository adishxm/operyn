#!/usr/bin/env python3
"""Tests for ADR-0008 provisional solo-dev governance mode, batch queue, invalidation, and release blocking."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BRAIN = ROOT / ".brain"


def run_brain(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, ".brain/brain.py", *args], cwd=cwd, capture_output=True, text=True, timeout=30)


def make_fixture(tmp: Path, mode: str = "provisional_solo_dev", hard_gates=None) -> Path:
    b = tmp / ".brain"
    for pid in ("P001", "P002", "P003"):
        (b / f".phases/{pid}").mkdir(parents=True)
        (b / f".report/{pid}").mkdir(parents=True)
    shutil.copy2(BRAIN / "brain.py", b / "brain.py")
    (tmp / ".gitattributes").write_text("* -text\n", encoding="utf-8")
    index = {
        "schema_version": 1,
        "phases": [
            {"id": "P001", "number": 1, "title": "Design Review Gate", "stage": "S1", "dependencies": [],
             "plan": ".phases/P001/PLAN.md", "acceptance": ".phases/P001/ACCEPTANCE.yaml", "tests": ".phases/P001/TESTS.json",
             "requires_independent_review": True},
            {"id": "P002", "number": 2, "title": "Local Reversible Impl", "stage": "S2", "dependencies": ["P001"],
             "plan": ".phases/P002/PLAN.md", "acceptance": ".phases/P002/ACCEPTANCE.yaml", "tests": ".phases/P002/TESTS.json",
             "requires_independent_review": False},
            {"id": "P003", "number": 3, "title": "Hard Release Gate", "stage": "S3", "dependencies": ["P002"],
             "plan": ".phases/P003/PLAN.md", "acceptance": ".phases/P003/ACCEPTANCE.yaml", "tests": ".phases/P003/TESTS.json",
             "requires_independent_review": True},
        ],
    }
    (b / "PHASE-INDEX.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    (b / "GOVERNANCE-MODE.json").write_text(json.dumps({
        "schema_version": 1,
        "mode": mode,
        "hard_release_gate_phases": ["P003"] if hard_gates is None else hard_gates,
        "provisional_batch_assignments": {"B1": ["P001"], "B2": ["P003"]},
        "release_allowed": False,
    }, indent=2), encoding="utf-8")
    (tmp / "ok_test.py").write_text("assert 1 + 1 == 2\n", encoding="utf-8")
    for pid in ("P001", "P002", "P003"):
        (b / f".phases/{pid}/PLAN.md").write_text(f"# {pid}\n", encoding="utf-8")
        (b / f".phases/{pid}/ACCEPTANCE.yaml").write_text(json.dumps({
            "schema_version": 1, "phase": pid,
            "criteria": [{"id": f"{pid}-A{n}", "description": "d"} for n in range(1, 5)],
            "review_required": pid in ("P001", "P003"),
        }), encoding="utf-8")
        (b / f".phases/{pid}/TESTS.json").write_text(json.dumps({
            "schema_version": 1, "phase": pid, "state": "IMPLEMENTED",
            "commands": [{"id": "ok", "argv": [sys.executable, "ok_test.py"], "cwd": ".", "timeout_seconds": 15,
                          "criteria": [f"{pid}-A1", f"{pid}-A2", f"{pid}-A3"]}],
        }), encoding="utf-8")
        (b / f".report/{pid}/REPORT.md").write_text(f"# {pid}\n", encoding="utf-8")
    subprocess.run(["git", "init", "-b", "main"], cwd=tmp, check=True, capture_output=True)
    subprocess.run(["git", "config", "core.autocrlf", "false"], cwd=tmp, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "fixture"], cwd=tmp, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "fixture@example.invalid"], cwd=tmp, check=True, capture_output=True)
    return tmp


class TestProvisionalSoloDevGovernance(unittest.TestCase):
    def test_live_repo_validate_and_p007_provisional_state(self):
        r_val = run_brain(ROOT, "validate")
        self.assertEqual(r_val.returncode, 0, r_val.stderr)
        self.assertIn("provisional_solo_dev", r_val.stdout)
        st = run_brain(ROOT, "status").stdout
        self.assertIn("P007 TEST_PASS_REVIEW_PENDING", st)
        self.assertIn("P008 READY", st)
        self.assertIn("P008 READY", run_brain(ROOT, "next").stdout)
        # Release must stay blocked
        rel = run_brain(ROOT, "release-check")
        self.assertNotEqual(rel.returncode, 0)
        self.assertIn("RELEASE_BLOCKED", rel.stderr)

    def test_provisional_unlocks_local_but_blocks_finalize_and_release_and_hard_gate(self):
        with tempfile.TemporaryDirectory() as d:
            repo = make_fixture(Path(d))
            self.assertEqual(run_brain(repo, "check", "P001").returncode, 0)
            att1 = sorted((repo / ".brain/.report/P001").glob("*Z"))[-1]
            # Incomplete report keeps P001 in REVIEW (does not unlock P002 yet)
            self.assertIn("P001 REVIEW", run_brain(repo, "status").stdout)
            self.assertIn("P002 LOCKED", run_brain(repo, "status").stdout)
            # Complete factual report -> TEST_PASS_REVIEW_PENDING -> P002 READY
            (att1 / "REPORT.md").write_text("# P001 factual report\n" + ("evidence line verified.\n" * 20), encoding="utf-8")
            st = run_brain(repo, "status").stdout
            self.assertIn("P001 TEST_PASS_REVIEW_PENDING", st)
            self.assertIn("P002 READY", st)
            # Finalize MUST reject P001 without REVIEW.json
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "p1"], cwd=repo, check=True, capture_output=True)
            sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
            fin = run_brain(repo, "finalize", "P001", "--commit", sha)
            self.assertNotEqual(fin.returncode, 0)
            self.assertIn("Genuine independent reviewer approval required", fin.stderr)
            # P002 can run and finalize locally (does not require review)
            self.assertEqual(run_brain(repo, "check", "P002").returncode, 0)
            att2 = sorted((repo / ".brain/.report/P002").glob("*Z"))[-1]
            (att2 / "REPORT.md").write_text("# P002 factual report\n" + ("evidence line verified.\n" * 20), encoding="utf-8")
            subprocess.run(["git", "add", "-A"], cwd=repo, check=True, capture_output=True)
            subprocess.run(["git", "commit", "-m", "p2"], cwd=repo, check=True, capture_output=True)
            sha2 = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
            self.assertEqual(run_brain(repo, "finalize", "P002", "--commit", sha2).returncode, 0)
            # Hard gate P003 MUST stay LOCKED while P001 is only provisional!
            self.assertIn("P003 LOCKED", run_brain(repo, "status").stdout)
            # Review queue lists P001 and P003 accurately
            rq = json.loads(run_brain(repo, "review-queue").stdout)
            self.assertEqual([e["phase"] for e in rq["entries"]], ["P001", "P003"])
            # Upstream REJECTED review invalidates downstream P002!
            (att1 / "REVIEW.json").write_text(json.dumps({
                "attempt": att1.name, "decision": "REJECTED", "reviewer": "rev", "evidence_note": "fix gap"
            }), encoding="utf-8")
            st_rej = run_brain(repo, "status").stdout
            self.assertIn("P001 REVIEW_REJECTED", st_rej)
            self.assertIn("P002 LOCKED", st_rej)
            # Release check blocked
            self.assertNotEqual(run_brain(repo, "release-check").returncode, 0)

    def test_strict_mode_keeps_downstream_locked(self):
        with tempfile.TemporaryDirectory() as d:
            repo = make_fixture(Path(d), mode="strict")
            self.assertEqual(run_brain(repo, "check", "P001").returncode, 0)
            att1 = sorted((repo / ".brain/.report/P001").glob("*Z"))[-1]
            (att1 / "REPORT.md").write_text("# P001 factual report\n" + ("evidence line verified.\n" * 20), encoding="utf-8")
            st = run_brain(repo, "status").stdout
            self.assertIn("P001 REVIEW", st)
            self.assertIn("P002 LOCKED", st)


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"SUMMARY: testsRun={result.testsRun} failures={len(result.failures)} errors={len(result.errors)} skipped={len(result.skipped)}")
    return 0 if (result.testsRun > 0 and not result.skipped and result.wasSuccessful()) else 1


if __name__ == "__main__":
    sys.exit(main())
