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

## Native Zeref (RAWRPHØS), no external mouth

In a virtual environment on a supported computer, install the existing runtime
with its optional native ML dependencies:

```bash
python -m pip install "cosmos-beast-box[ml] @ git+https://github.com/NavisWORLD/The-beast-box-.git"
zeref-native install
zeref-native info
zeref-native prompt "What is an apple?"
```

The new `zeref-native` command is separate from the historical `zeref` Ollama
launcher. `install` explicitly fetches the current approved main public pin
and its exact release archive, verifies archive and every native checkpoint
file against their SHA-256 receipts, and atomically selects the immutable
local checkpoint under `~/.beastbox/native`. Already verified pins are reused;
prior pins are not deleted. The install has a 4 GiB compressed/expanded bound
and needs sufficient disk space for staging plus the completed checkpoint.
The release includes optimizer state for lineage integrity, but inference does
not deserialize it. `info` loads actual tensors, and `prompt` runs the native
model locally with no teacher, no network and no shell/tool authority. This
is an inference entry point, not the full browser Talk/Call sensor/persistence
experience or a claim of fluent instruction following. The app remains at
[Zeref on GitHub Pages](https://navisworld.github.io/NavisWORLD/).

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


## CST Memory Garden

Research and architecture: Cory Shane Davis, Cosmic Synapse Theory.
[Foundational deposit (September 26, 2024)](https://doi.org/10.5281/zenodo.17574447) ·
[BEAST BOX](https://github.com/NavisWORLD/The-beast-box-) ·
[Live Zeref](https://navisworld.github.io/NavisWORLD/).

The existing durable runtime supplies the private diary and chain; the garden
adds named reflection, rumination and meditation receipts. It does not replace
the native model, sensors, HER54, cond62, or Hebbian fast weights.

```bash
beastbox garden init --data-dir .beastbox/my-beast
beastbox runtime chat --data-dir .beastbox/my-beast "A pear is a fruit"
beastbox garden reflect --data-dir .beastbox/my-beast
beastbox garden ruminate --data-dir .beastbox/my-beast
beastbox garden meditate --data-dir .beastbox/my-beast
beastbox garden plan --data-dir .beastbox/my-beast
beastbox garden review --data-dir .beastbox/my-beast
beastbox garden vault --data-dir .beastbox/my-beast --out .beastbox/my-notebook
```

Add `--include-private` only for your own local notebook. Do not upload that
folder. The default vault is redacted, and its Markdown files never become
instructions or history. New local profiles receive a starter principles file;
Garden initialization binds the principles to the existing runtime continuity.
Explicit category corrections and preferences become local candidates for
review, never automatically admitted to shared training. Reflect, Ruminate
and Meditate do not invoke a model or claim semantic recall. The generic
durable runtime does not assert a native pin; its vault marks pin/cycle ABSENT.
The repository diary mirror records the exact approved public pin and is
regenerated on diary tick and promotion, without private Talk or Call content.
