"""Retired deployment provider must stay off at either project root."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_no_git_deployments_on_any_branch():
    for directory in (ROOT, ROOT / "apps/beastbox-cloud"):
        config = json.loads((directory / "vercel.json").read_text(encoding="utf-8"))
        assert config["git"]["deploymentEnabled"] is False, directory
