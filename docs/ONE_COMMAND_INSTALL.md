# One-command Beast Box installation

Beast Box already ships as the `cosmos-beast-box` Python distribution with a
`beastbox` command-line entry point. This guide makes the supported install
path easy to copy without replacing an existing checkout or runtime.

## Recommended application install

Install the application into an isolated environment with pipx:

```bash
python -m pip install --user pipx
python -m pipx ensurepath
pipx install "git+https://github.com/NavisWORLD/The-beast-box-.git"
beastbox setup
beastbox doctor
```

Open a new terminal if your shell does not yet see the pipx application path.
This installs the current default branch from GitHub. It is not a PyPI release
and does not claim that a `cosmos-beast-box` version is published on PyPI.

## Alternative: ordinary pip in a virtual environment

```bash
python -m venv .venv
```

Activate the environment, then run:

```bash
python -m pip install --upgrade pip
python -m pip install "git+https://github.com/NavisWORLD/The-beast-box-.git"
beastbox setup
beastbox doctor
```

Windows PowerShell activation:

```powershell
.venv\Scripts\Activate.ps1
```

Linux/macOS activation:

```bash
source .venv/bin/activate
```

## Bring your own model

The core package does not download a model or require a hosted inference
provider. To use an already-running local Ollama service:

```bash
beastbox setup --provider ollama --ollama-url http://127.0.0.1:11434
cosmic.cypher-cli models scan-ollama
cosmic.cypher-cli models list
```

Add a model using Ollama's own model manager, then select it through the
Cosmic Cypher model registry. Local inference adapters are restricted to
loopback endpoints by the existing runtime security boundary.

For a local GGUF file:

```bash
python -m pip install "cosmos-beast-box[local-llm]"
cosmic.cypher-cli gguf inspect ./models/model.gguf
```

The package extras are optional. Install only the integrations you intend to
use:

- `quantum`: Qiskit and IBM Runtime client libraries
- `azure`: Azure Quantum SDK and identity libraries
- `huggingface`: Hugging Face Hub downloader
- `ml`: PyTorch, NumPy, Safetensors and Tokenizers
- `local-llm`: llama.cpp Python runtime
- `secure`: cryptography
- `muse`: Bluetooth sensor support

## What setup does

`beastbox setup` creates missing owner-controlled configuration, data,
evidence and proposal directories, then runs the existing non-destructive
health checks. It preserves existing files. It does not:

- download model weights;
- start background services;
- submit IBM or Azure Quantum jobs;
- read or upload API keys;
- overwrite existing Beast data or checkpoints.

Use `beastbox doctor` whenever you want to inspect the installation again.
Real quantum hardware remains an explicit, separate opt-in operation.

## From source

For contributors working in a clone:

```bash
python -m pip install -e ".[dev]"
beastbox setup
python -m pytest
```

See [the complete installation guide](INSTALL.md) for the existing runtime,
model, research, and native build workflows.
