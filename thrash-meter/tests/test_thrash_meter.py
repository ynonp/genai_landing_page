"""Stdlib tests for thrash_meter.py.

Each test writes a Stop-hook event JSON to a temp file pointing
``transcript_path`` at one of the fixtures, then runs the hook via
``--self-test`` with ``THRASH_NO_COLOR=1`` so assertions are ANSI-free.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HOOK = os.path.join(ROOT, "plugins", "thrash-meter", "hooks", "thrash_meter.py")
FIXTURES = os.path.join(HERE, "fixtures")


def run_hook(fixture: str, stop_hook_active: bool = False, extra_env: dict | None = None):
    transcript_path = os.path.join(FIXTURES, fixture)
    event = {
        "transcript_path": transcript_path,
        "stop_hook_active": stop_hook_active,
    }
    with tempfile.NamedTemporaryFile(
        "w", suffix=".json", delete=False, encoding="utf-8"
    ) as f:
        json.dump(event, f)
        event_path = f.name
    try:
        env = os.environ.copy()
        env["THRASH_NO_COLOR"] = "1"
        if extra_env:
            env.update(extra_env)
        proc = subprocess.run(
            [sys.executable, HOOK, "--self-test", event_path],
            capture_output=True,
            text=True,
            env=env,
        )
        return proc
    finally:
        try:
            os.unlink(event_path)
        except OSError:
            pass


class ThrashMeterTests(unittest.TestCase):
    def test_clean_implement_is_steady(self):
        proc = run_hook("clean_implement.jsonl")
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("phase=implement", proc.stderr)
        self.assertIn("STEADY", proc.stderr)

    def test_plan_exploring_passes_silently(self):
        proc = run_hook("plan_exploring.jsonl")
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("phase=plan", proc.stderr)
        self.assertTrue(
            ("EXPLORING" in proc.stderr) or ("WANDERING" in proc.stderr),
            msg=proc.stderr,
        )

    def test_implement_thrash_trips_breaker(self):
        proc = run_hook("thrash_implement.jsonl")
        self.assertEqual(proc.returncode, 2, msg=proc.stderr)
        self.assertIn("Discovery markers fired heavily", proc.stderr)
        self.assertIn("Stop implementing", proc.stderr)

    def test_stop_hook_active_suppresses_breaker(self):
        proc = run_hook("thrash_already_active.jsonl", stop_hook_active=True)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertNotIn("Stop implementing", proc.stderr)

    def test_threshold_env_var_is_respected(self):
        # Clean implement scores 0 — with threshold=1 the breaker still
        # should not fire (0 < 1). With threshold=1 on the thrash fixture
        # the breaker fires. We verify both directions.
        proc_low = run_hook(
            "thrash_implement.jsonl", extra_env={"THRASH_BREAKER_THRESHOLD": "1"}
        )
        self.assertEqual(proc_low.returncode, 2, msg=proc_low.stderr)
        # Set the threshold absurdly high — breaker should not fire even on
        # the thrashy fixture.
        proc_high = run_hook(
            "thrash_implement.jsonl",
            extra_env={"THRASH_BREAKER_THRESHOLD": "9999"},
        )
        self.assertEqual(proc_high.returncode, 0, msg=proc_high.stderr)
        self.assertNotIn("Stop implementing", proc_high.stderr)

    def test_quiet_suppresses_passive_gauge(self):
        proc = run_hook("clean_implement.jsonl", extra_env={"THRASH_QUIET": "1"})
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertEqual(proc.stderr.strip(), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
