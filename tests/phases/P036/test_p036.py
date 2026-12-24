"""P036 long-session context accuracy, compaction & restart recovery acceptance (batch B2)."""
import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.cce.history import EventSourcedStore
from operyn.cce.compactor import compact_history
from operyn.cce.packer import pack_context
from operyn.cce.decisions import DecisionLedger
from operyn.cce.corrections import MemoryFactStore
class T(unittest.TestCase):
    def test_a1_a2_a3_long_session_restart_recovery(self):
        with tempfile.TemporaryDirectory() as d:
            dbp = Path(d) / "cce.db"
            s = EventSourcedStore(dbp)
            for i in range(40):
                s.append_message("p1", "user" if i % 2 == 0 else "assistant", f"turn-{i}")
            s.save_checkpoint("cp-final", "p1", {"decision": "D-KEEP", "turns": 40})
            s.close()
            # Restart from disk
            s2 = EventSourcedStore(dbp)
            msgs = s2.get_messages("p1")
            self.assertEqual(len(msgs), 40)
            self.assertEqual(s2.load_checkpoint("cp-final")["decision"], "D-KEEP")
            s2.close()
            recs = [{"id": "crit", "content": "No fake PASS", "critical": True}] + [{"id": str(m["seq"]), "content": m["content"]} for m in msgs]
            comp = compact_history(recs, max_recent=4)
            self.assertEqual(comp["critical_facts"][0]["content"], "No fake PASS")
            packed = pack_context(comp["critical_facts"] + [{"id": "leak", "priority": 99, "content": "Bearer secret123"}], max_tokens=50)
            self.assertEqual([p["id"] for p in packed["packed"]], ["crit"])
            dl = DecisionLedger(); dl.record_decision("D1", "Keep", "ok", "owner")
            ms = MemoryFactStore(); ms.correct_by_user("k", "v")
            self.assertEqual(len(dl.active_decisions()), 1)
if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    print(f"SUMMARY: testsRun={r.testsRun} failures={len(r.failures)} errors={len(r.errors)} skipped={len(r.skipped)}")
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
