"""Exercise the eight workflow branches with a local stub, no network or dispatch."""
import os
from pathlib import Path
import subprocess
import textwrap
import unittest

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"
BRANCHES = {
    "talk-to-zeref": ("zeref-talk-lessons", "talk-data"),
    "zeref-instruct-loop": ("zeref-talk-lessons", "talk-data"),
    "zeref-diary-loop": ("zeref-diary", "diary"),
    "zeref-appetite-loop": ("zeref-appetite-loop", "appetite-data"),
    "zeref-self-study": ("zeref-self-study", "study-data"),
    "zeref-spark-loop": ("zeref-spark", "spark"),
    "zeref-live-tick-loop": ("zeref-live-tick", "live"),
    "chsh-game-daily-ibm": ("chsh-game-data", "data"),
}


class CheckoutTests(unittest.TestCase):
    def test_only_explicit_absence_allows_initialization(self):
        for name, (branch, dest) in BRANCHES.items():
            source = (WORKFLOWS / (name + ".yml")).read_text()
            self.assertNotIn("git ls-remote", source)
            self.assertNotIn("git clone ", source)
            self.assertNotRegex(source, r"git push[^\n]*(--force| -f\b)")
            if "sparse-checkout:" in source:
                self.assertIn("sparse-checkout: |\n            scripts/zeref_onyxx_checkout.sh", source)
            start = source.index("          if checkout_status=")
            end = source.index("            mkdir " + dest + " && cd " + dest + " && git init -q -b " + branch, start)
            guard = textwrap.dedent(source[start:end])
            self.assertIn(f'bash scripts/zeref_onyxx_checkout.sh "$remote" {branch} {dest}', guard)
            # Stop at the first initialization command. Never execute a workflow body.
            harness = """set -Eeuo pipefail
remote=mock
bash() { echo "$STATUS"; return "$RC"; }
""" + guard + '  echo INITIALIZE\nfi\n'
            for rc, msg, init in [(0, "ready", False), (1, "", False),
                                  (2, "", False), (124, "", False),
                                  (2, "Onyxx branch confirmed absent", True)]:
                with self.subTest(workflow=name, rc=rc, msg=msg):
                    result = subprocess.run(["bash", "-c", harness], capture_output=True,
                                            text=True, timeout=5,
                                            env=dict(os.environ, STATUS=msg, RC=str(rc)))
                    self.assertEqual("INITIALIZE" in result.stdout, init)
                    self.assertEqual(result.returncode, 0 if init else rc)

    def test_read_only_diary_and_qpu_guard(self):
        live = (WORKFLOWS / "zeref-live-tick-loop.yml").read_text()
        self.assertIn('bash scripts/zeref_onyxx_checkout.sh "$remote" zeref-diary diary || exit 1', live)
        chsh = (WORKFLOWS / "chsh-game-daily-ibm.yml").read_text()
        self.assertRegex(chsh, r"chsh-game:\s+needs: tests\s+if: .*github.event_name != 'pull_request'")
