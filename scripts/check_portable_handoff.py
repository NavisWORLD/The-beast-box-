"""Cross-runner handoff acceptance using the installed package.

Export on one machine, verify the bundle by manifest hash, import on
another, then prove: inspect fingerprints identical (checkpoint,
memory digest, state sha, ledger head), dropped 0, chat recall of the
remembered code word, and restore defaults grant no tool permission.
"""

import argparse
import json
from pathlib import Path
import platform
from beastbox.durable import DurableRuntime
from beastbox.portable_state import (
    export_snapshot, import_snapshot, verify_snapshot)
from beastbox.runtime_cli import SimulatorDemoProvider

FINGERPRINT_FIELDS = (
    "system_id", "checkpoint_sha256", "sequence", "turn",
    "memory_digest", "state_sha256", "ledger_head",
)

p = argparse.ArgumentParser()
p.add_argument("operation", choices=["export", "import"])
p.add_argument("--bundle", type=Path, required=True)
p.add_argument("--state", type=Path, required=True)
p.add_argument("--receipt", type=Path, required=True)
a = p.parse_args()
if a.operation == "export":
    runtime = DurableRuntime(a.state, allow_simulated_tool=True)
    runtime.respond("Remember the portable code word is SUNFLOWER.")
    before = runtime.inspect()
    runtime.close()
    result = {"source_platform": platform.platform(), "before": before,
              "export": export_snapshot(a.state, a.bundle)}
    a.receipt.write_text(json.dumps(result, indent=2))
else:
    source = json.loads(a.receipt.read_text())
    manifest_sha = source["export"]["manifest_sha256"]
    verified = verify_snapshot(a.bundle, manifest_sha)
    imported = import_snapshot(a.bundle, a.state, manifest_sha)
    runtime = DurableRuntime(a.state)
    after = runtime.inspect()
    assert after == source["before"]
    fingerprints = {
        field: {"source": source["before"][field], "restored": after[field],
                "identical": source["before"][field] == after[field]}
        for field in FINGERPRINT_FIELDS
    }
    assert all(f["identical"] for f in fingerprints.values())
    dropped = source["before"]["sequence"] - after["sequence"]
    assert dropped == 0
    response = runtime.respond("Recall the portable code word")
    assert "SUNFLOWER" in response["model"]["prompt"]
    runtime.swap_provider(SimulatorDemoProvider())
    denied = runtime.respond("Move the simulator")
    assert not runtime.policy.allowed
    assert denied["tool_result"]["authorized"] is False
    runtime.close()
    a.receipt.with_name("handoff-result.json").write_text(
        json.dumps(
            {
                "passed": True,
                "source": source,
                "destination_platform": platform.platform(),
                "verify": verified,
                "import": imported,
                "fingerprints": fingerprints,
                "fingerprints_identical": True,
                "dropped": dropped,
                "retrieved_memory": True,
                "authority_transferred": False,
                "restore_tool_permission": False,
                "physical_usb_tested": False,
            },
            indent=2,
        )
    )
