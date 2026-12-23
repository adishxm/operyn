#!/usr/bin/env python3
"""Executable tests for P011 (A1, A2, A3)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.spikes.p011_ipc_stream import LocalRunnerIPCServer, call_runner


class TestP011IPCStream(unittest.TestCase):
    def setUp(self):
        self.srv = LocalRunnerIPCServer()
        self.srv.start()

    def tearDown(self):
        self.srv.stop()

    def test_a2_rejects_unauthorized_client(self):
        ev = call_runner(self.srv.port, "wrong-token")
        self.assertEqual(ev, [{"error": "UNAUTHORIZED"}])

    def test_a2_ordered_stream_cancel_and_reconnect(self):
        chunks = ["c0", "c1", "c2", "c3"]
        full = call_runner(self.srv.port, self.srv.auth_token, chunks=chunks)
        got = [(e["seq"], e["data"]) for e in full if e.get("event") == "CHUNK"]
        self.assertEqual(got, [(0, "c0"), (1, "c1"), (2, "c2"), (3, "c3")])
        self.assertEqual(full[-1]["event"], "DONE")
        # Cancel mid-stream
        cancelled = call_runner(self.srv.port, self.srv.auth_token, chunks=chunks, cancel_after=2)
        self.assertEqual([e["seq"] for e in cancelled if e["event"] == "CHUNK"], [0, 1])
        self.assertEqual(cancelled[-1], {"event": "CANCELLED", "seq": 2})
        # Reconnect from seq 2
        resumed = call_runner(self.srv.port, self.srv.auth_token, chunks=chunks, resume_from=2)
        self.assertEqual([e["data"] for e in resumed if e["event"] == "CHUNK"], ["c2", "c3"])
        self.assertEqual(resumed[-1]["event"], "DONE")

    def test_a1_contract_doc_exists(self):
        self.assertTrue((ROOT / "docs/spikes/P011-IPC-CONTRACT.md").is_file())


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    r = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"SUMMARY: testsRun={r.testsRun} failures={len(r.failures)} errors={len(r.errors)} skipped={len(r.skipped)}")
    return 0 if (r.testsRun > 0 and not r.skipped and r.wasSuccessful()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
