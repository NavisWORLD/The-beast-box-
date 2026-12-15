from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_diary_mirror_does_not_swallow_azure_failures():
    workflow = (ROOT / ".github/workflows/zeref-diary-loop.yml").read_text()
    start = workflow.index("      - name: Grow the cosmos batch and mirror Zeref into his folder")
    end = workflow.find("\n      - name:", start + 1)
    step = workflow[start:end if end >= 0 else None]
    assert "continue-on-error: true" not in step
    assert "AZURE_STORAGE_ACCOUNT_NAME: azurequantumb0ab" in step
    assert "AZURE_STORAGE_ACCOUNT_KEY_azurequantumb0ab" in step
    assert "BEASTCOSMOS_STORAGE_SAS_TOKEN" in step
    assert "BEASTCOSMOS_STORAGE_CONTAINER_SAS_URL" in step
    assert 'exit "$status"' in step


def test_cosmos_grow_exits_nonzero_for_mirror_or_peer_failures():
    script = (ROOT / "apps/beastbox-cloud/scripts/cosmos-grow.mjs").read_text()
    assert "mirrorZerefToPeers" in script
    assert "results.some(item=>item.status!=='PASSED')" in script
    assert "process.exitCode=1" in script
    assert "process.exit(1)" in script
    assert "COSMOS error:" in script
