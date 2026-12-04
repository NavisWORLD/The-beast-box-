from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def text(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_release_071_is_version_consistent_and_source_bound() -> None:
    pyproject = text("pyproject.toml")
    package = text("beastbox/__init__.py")
    portable = text(".github/workflows/portable-products.yml")
    release = text(".github/workflows/release.yml")

    assert 'version = "0.7.1"' in pyproject
    assert '__version__ = "0.7.1"' in package
    assert "0.6.0" not in portable
    assert "RELEASE_NOTES_0.7.1.md" in release
    assert "origin/main" in release and "GITHUB_SHA" in release


def test_release_071_active_identity_is_consistent() -> None:
    assert 'version = "0.7.1"' in text("pyproject.toml")
    assert '__version__ = "0.7.1"' in text("beastbox/__init__.py")

    android = text("apps/android/app/build.gradle.kts")
    assert 'versionCode = 701' in android
    assert 'versionName = "0.7.1"' in android
    assert "0.7.1" in text("apps/android/scripts/build_receipt.py")

    ios = text("apps/ios/project.yml")
    assert "MARKETING_VERSION: '0.7.1'" in ios
    assert "CURRENT_PROJECT_VERSION: '8'" in ios




def test_release_071_requires_canonical_ci_config_and_web_gates() -> None:
    release = text(".github/workflows/release.yml")
    for workflow in ("ci.yml", "config-contract.yml", "web-runtime.yml"):
        assert f"uses: ./.github/workflows/{workflow}" in release
    for job in ("canonical-ci", "configuration-contract", "web-runtime"):
        assert job in release


def test_release_071_public_kit_contains_standalone_web_client() -> None:
    builder = text("scripts/build_release_kit.py")
    for asset in (
        "html/index.html",
        "html/standalone.html",
        "html/styles.css",
        "html/app.js",
        "html/policy.js",
        "html/profiles.js",
        "html/manifest.webmanifest",
        "html/sw.js",
        "html/icon.svg",
        "html/README.md",
    ):
        assert asset in builder


def test_public_stranger_smoke_follows_published_release_and_public_checksums() -> None:
    smoke = text(".github/workflows/public-release-wheel-smoke.yml")
    assert "release:" in smoke and "published" in smoke
    assert "SHA256SUMS.txt" in smoke
    assert "source_checkout_used" in smoke
    assert "standalone.html" in smoke
    assert "beastbox-cosmic" in smoke
    assert "0.6.0" not in smoke


def test_release_071_notes_preserve_v070_audit_history() -> None:
    notes = text("docs/closure/RELEASE_NOTES_0.7.1.md")
    assert "Synapse Trace" in notes
    assert "v0.7.0" in notes
    assert "historical" in notes.lower()
    assert "public stranger" in notes.lower()
