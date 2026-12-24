"""Safe first-run setup for a local Beast Box installation."""

from __future__ import annotations

from pathlib import Path

from .config import RuntimeConfig
from .doctor import run_doctor


def prepare_install(
    config_path: str | Path = "beastbox.json",
    *,
    provider: str = "reference",
    ollama_url: str = "http://127.0.0.1:11434",
    model: str | None = None,
) -> dict:
    """Create missing owner-controlled directories and run non-destructive checks.

    Existing configuration and data are preserved. This function never downloads
    models, submits cloud jobs, reads credentials, or starts a network service.
    """
    config_file = Path(config_path)
    config = RuntimeConfig.load(config_file)
    directories = [
        Path(config.data_dir),
        Path(config.evidence_dir),
        Path(config.proposals_dir),
    ]
    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)

    diagnostics = run_doctor(
        ollama_url,
        data_dir=Path(config.data_dir),
        provider=provider,
        model=model or (config.local_model_name if provider == "ollama" else None),
    )
    return {
        "status": "ready" if diagnostics.get("ok") else "needs_attention",
        "config": str(config_file),
        "created_or_verified_directories": [str(path) for path in directories],
        "provider": provider,
        "model": model or (config.local_model_name if provider == "ollama" else None),
        "diagnostics": diagnostics,
        "network_policy": (
            "loopback-only provider check; no model download or inference"
            if provider == "ollama"
            else "no network access; reference fixture only"
        ),
        "next_steps": [
            "beastbox doctor",
            "cosmic.cypher-cli models scan-ollama",
            "cosmic.cypher-cli models list",
        ],
    }
