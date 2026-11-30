import json

from scripts.zeref_growth_checkpoint import build_growth_manifest, write_growth_manifest


def test_manifest_is_valid_json_with_multiline_fields(tmp_path):
    manifest = build_growth_manifest(
        run_id="24,613,724",
        layers_before=44,
        layers_after=48,
        notes="line one\nline two\nline three with \"quotes\" and \\ backslash",
    )
    path = tmp_path / "snapshot_manifest.json"
    write_growth_manifest(manifest, path)

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["notes"] == "line one\nline two\nline three with \"quotes\" and \\ backslash"
    assert data["layers_after"] == 48


def test_manifest_roundtrip_is_byte_stable(tmp_path):
    manifest = build_growth_manifest(
        run_id="24,613,724",
        layers_before=44,
        layers_after=48,
        notes="line one\nline two",
    )
    path1 = tmp_path / "m1.json"
    path2 = tmp_path / "m2.json"
    write_growth_manifest(manifest, path1)
    reloaded = json.loads(path1.read_text(encoding="utf-8"))
    write_growth_manifest(reloaded, path2)
    assert path1.read_bytes() == path2.read_bytes()
