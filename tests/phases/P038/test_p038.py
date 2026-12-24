import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from operyn.models.adapter import ModelRequest
from operyn.models.hosted import HostedProviderAdapter, make_nemotron_fixture
class T(unittest.TestCase):
    def test_a1_a2_a3(self):
        ad = make_nemotron_fixture()
        self.assertFalse(ad.live_api_connected)
        self.assertIn("nvidia_nemotron", ad.invoke(ModelRequest("ping")).text)
        with self.assertRaises(ValueError): HostedProviderAdapter("p", "m", "sk-plaintext-nope")
if __name__ == "__main__":
    res = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__]))
    raise SystemExit(0 if res.testsRun and not res.skipped and res.wasSuccessful() else 1)
