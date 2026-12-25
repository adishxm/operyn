import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.runtime.takeover import ControlHandoff, ExclusiveControlLease

class T(unittest.TestCase):
    def test_a_control_handoff_compat(self):
        c = ControlHandoff()
        c.assert_agent_may_act()
        c.manual_takeover()
        with self.assertRaises(PermissionError):
            c.assert_agent_may_act()
        with self.assertRaises(PermissionError):
            c.return_control_to_agent(False)
        c.return_control_to_agent(True)
        c.assert_agent_may_act()

    def test_b_exclusive_lease_seq_cross_ws_and_fail_closed(self):
        lease = ExclusiveControlLease("ws-alpha", default_ttl_s=30.0)
        vt = lease.issue_viewer_token()
        # Human rejected while agent holds control
        with self.assertRaises(PermissionError):
            lease.validate_human_input(workspace_id="ws-alpha", viewer_token=vt["viewer_token"], lease_id=vt["lease_id"], seq=1)
        # Takeover revokes agent lease atomically
        h = lease.manual_takeover()
        with self.assertRaises(PermissionError):
            lease.assert_agent_may_act()
        # Cross-workspace & bad token rejected
        with self.assertRaises(PermissionError):
            lease.validate_human_input(workspace_id="ws-beta", viewer_token=h["viewer_token"], lease_id=h["lease_id"], seq=1)
        with self.assertRaises(PermissionError):
            lease.validate_human_input(workspace_id="ws-alpha", viewer_token="forged", lease_id=h["lease_id"], seq=1)
        # Track held modifier & reject replayed sequence
        lease.validate_human_input(workspace_id="ws-alpha", viewer_token=h["viewer_token"], lease_id=h["lease_id"], seq=1, event_type="keyDown", key="Control")
        with self.assertRaises(PermissionError):
            lease.validate_human_input(workspace_id="ws-alpha", viewer_token=h["viewer_token"], lease_id=h["lease_id"], seq=1)
        # Disconnect releases held key fail-closed & keeps agent paused
        self.assertEqual(lease.fail_closed_disconnect(), ["Control"])
        with self.assertRaises(PermissionError):
            lease.assert_agent_may_act()
        # Return control requires explicit confirmation & revokes old human lease
        lease.return_control_to_agent(owner_confirmed=True)
        lease.assert_agent_may_act()
        with self.assertRaises(PermissionError):
            lease.validate_human_input(workspace_id="ws-alpha", viewer_token=h["viewer_token"], lease_id=h["lease_id"], seq=2)

if __name__ == "__main__":
    r = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if r.testsRun and not r.skipped and r.wasSuccessful() else 1)
