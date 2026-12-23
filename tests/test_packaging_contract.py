"""Packaging contract: a stranger can pip install and wake the Beast.

Text-level checks so the test runs on Python 3.10 without tomllib.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_pyproject_declares_installable_package():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "cosmos-beast-box"' in text
    assert 'beastbox = "beastbox.cli:main"' in text
    assert 'license = "Apache-2.0"' in text
    # routing.json is loaded via Path(__file__) at runtime; it must ship.
    assert '"routing.json"' in text
    assert (ROOT / "beastbox" / "routing.json").exists()


def test_manifest_ships_package_data_in_sdist():
    manifest = (ROOT / "MANIFEST.in").read_text(encoding="utf-8")
    assert "graft beastbox" in manifest
    assert "include LICENSE" in manifest


def test_readme_documents_one_line_install():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "pip install git+https://github.com/NavisWORLD/The-beast-box-.git" in readme
    assert "pip install cosmos-beast-box" in readme


def test_desktop_entry_points_and_smoke_are_wired():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'beastbox-desktop = "beastbox.desktop:main"' in text
    assert 'beastbox-desktop-gui = "beastbox.desktop:main"' in text
    workflow = (ROOT / ".github" / "workflows" / "package.yml").read_text(encoding="utf-8")
    assert "beastbox-desktop --smoke" in workflow
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "beastbox-desktop --data-dir ./my-beast" in readme
