#!/usr/bin/env python3
"""Executable tests for P010 (A1, A2, A3)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from operyn.spikes.p010_tool_calling import ToolCallError, normalize_tool_call, redact_secrets


class TestP010ToolCalling(unittest.TestCase):
    def test_a1_a2_normalizes_all_four_provider_shapes(self):
        cases = [
            ("openai_compat", {"id": "c1", "function": {"name": "echo_summary", "arguments": {"text": "hi", "max_len": 10}}}),
            ("anthropic_compat", {"id": "c2", "name": "echo_summary", "input": {"text": "hi"}}),
            ("gemini_compat", {"call_id": "c3", "name": "echo_summary", "args": {"text": "hi"}}),
            ("ollama_local", {"function": {"name": "echo_summary", "arguments": {"text": "hi"}}}),
        ]
        for prov, payload in cases:
            with self.subTest(provider=prov):
                res = normalize_tool_call(prov, payload)
                self.assertEqual(res.tool_name, "echo_summary")
                self.assertEqual(res.arguments["text"], "hi")

    def test_a3_rejects_bad_provider_unknown_tool_bad_args_and_redacts_keys(self):
        with self.assertRaises(ToolCallError):
            normalize_tool_call("unknown_provider", {})
        with self.assertRaises(ToolCallError):
            normalize_tool_call("openai_compat", {"function": {"name": "rm_rf", "arguments": {}}})
        with self.assertRaises(ToolCallError):
            normalize_tool_call("anthropic_compat", {"name": "echo_summary", "input": {"text": 123}})
        with self.assertRaises(ToolCallError):
            normalize_tool_call("gemini_compat", {"name": "echo_summary", "args": {"text": "ok", "evil": True}})
        self.assertNotIn("sk-test1234567890abcd", redact_secrets("key=sk-test1234567890abcd"))
        self.assertEqual(redact_secrets("Authorization: Bearer abc.def.ghi"), "Authorization: [REDACTED]")


def main() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    r = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"SUMMARY: testsRun={r.testsRun} failures={len(r.failures)} errors={len(r.errors)} skipped={len(r.skipped)}")
    return 0 if (r.testsRun > 0 and not r.skipped and r.wasSuccessful()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
