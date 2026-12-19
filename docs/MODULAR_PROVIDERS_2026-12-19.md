# Modular providers, tokenizer and optimizer backend

Cory order 2026-12-19: users can add their Ollama API key etc,
everything modular, all models load, optimizer and tokenizer using the
backend fixes everything.

## Providers, one interface

Local free models default (SmolLM2 shelf, Apache-2.0, no key), Ollama
local endpoint, Ollama cloud with user key, OpenAI-compatible with user
key, custom endpoint. Interface: list models, load, generate streaming,
cancel. Page implementation `docs/onyxx-providers.mjs` in the Pages
repo; backend mirror `beastbox/model_providers.py` here.

Privacy: keys live only in the user's browser local storage on their
device (page) or environment (backend), sent only to the chosen
provider in an Authorization header, never in a URL, never logged,
never in receipts, masked input, clear button. Settings exports never
carry keys; keys store apart from settings.

All models load: resident, streaming, slow modes from the model policy.
Bigger means slower, not blocked. Governor peak estimate, smallest
quantization first, serialized generation, checkpoint and resume,
cancel without refresh.

## Tokenizer truth

Each model tokenizes with its own tokenizer. Pinned mouth vocab 4096 in
its worker. Guest models use their published tokenizers in their
worker. Provider models tokenize server side. The folded-context
optimizer estimates tokens at 4 chars per token only to bound the
resident set; it never claims to be a model tokenizer.

## Optimizer backend

Context folding before generation: last turns verbatim, older turns an
extractive digest labelled compression, dropped always 0 receipted,
reply caps by mode. Training optimizer unchanged: gentle candidate
grid, anchor, gate decides promotion. Hebbian fast weights update per
lived turn with receipts. Growth lattice expands width, depth, vocab
function-preserving with manifest v2. Browser runs page generation and
folding; Actions backend runs training, teachers, study, promotion.
