from __future__ import annotations

import json
from pathlib import Path

from beastbox import doctor, installer


def test_prepare_install_creates_missing_paths_without_overwriting_config(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    data_dir = tmp_path / "private-data"
    evidence_dir = tmp_path / "private-evidence"
    proposals_dir = tmp_path / "private-proposals"
    config_path = tmp_path / "beastbox.json"
    config_path.write_text(
        json.dumps(
            {
                "data_dir": str(data_dir),
                "evidence_dir": str(evidence_dir),
                "proposals_dir": str(proposals_dir),
            }
        ),
        encoding="utf-8",
    )
    existing = data_dir / "keep.txt"
    data_dir.mkdir()
    existing.write_text("preserve-me", encoding="utf-8")
    original_config = config_path.read_bytes()
    monkeypatch.setattr(installer, "run_doctor", lambda *args, **kwargs: {"ok": True})

    result = installer.prepare_install(config_path)

    assert result["status"] == "ready"
    assert all(path.is_dir() for path in (data_dir, evidence_dir, proposals_dir))
    assert existing.read_text(encoding="utf-8") == "preserve-me"
    assert config_path.read_bytes() == original_config
    assert result["network_policy"].startswith("no network access")


def test_prepare_install_reports_failed_diagnostics(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(installer, "run_doctor", lambda *args, **kwargs: {"ok": False})

    result = installer.prepare_install(tmp_path / "beastbox.json")

    assert result["status"] == "needs_attention"


def test_doctor_accepts_empty_first_run_directories(tmp_path, monkeypatch):
    from beastbox import optional_resources, sealed_storage

    root = tmp_path / ".beastbox"
    (root / "evidence").mkdir(parents=True)
    (root / "proposals").mkdir()
    monkeypatch.setattr(doctor, "package_integrity", lambda: {"status": "UNAVAILABLE"})
    monkeypatch.setattr(optional_resources, "resource_status", lambda: {})
    monkeypatch.setattr(sealed_storage, "encryption_status", lambda **kwargs: {"status": "not-configured"})

    result = doctor.run_doctor(data_dir=root)

    assert result["recovery"] == {"status": "COLD_START"}
    assert result["ok"] is True


def test_doctor_still_rejects_existing_unverified_user_data(tmp_path, monkeypatch):
    from beastbox import optional_resources, sealed_storage

    root = tmp_path / ".beastbox"
    (root / "evidence").mkdir(parents=True)
    (root / "proposals").mkdir()
    (root / "evidence" / "prior-record.json").write_text("preserve", encoding="utf-8")
    monkeypatch.setattr(doctor, "package_integrity", lambda: {"status": "UNAVAILABLE"})
    monkeypatch.setattr(optional_resources, "resource_status", lambda: {})
    monkeypatch.setattr(sealed_storage, "encryption_status", lambda **kwargs: {"status": "not-configured"})

    result = doctor.run_doctor(data_dir=root)

    assert result["recovery"]["status"] == "FAILED"
    assert result["ok"] is False
