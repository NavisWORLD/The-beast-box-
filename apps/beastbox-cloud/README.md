# BEAST BOX // COSMIC CHAOS 🌌

## Spark Beasts (public)

`/spark/index.html` is a static section (also rewritten from `/spark`). Visitors spark a game companion from a simulated or consented Muse signal and one recorded IBM count distribution. The page does not use the owner password. See `spark-beasts/README.md`.

## GitHub and local execution

Open [Zeref Live Math](https://navisworld.github.io/NavisWORLD/live-math.html)
for browser inference. GitHub Pages serves the static files. GitHub Actions
handles training and model releases. The Next.js workspace remains available
for local development. Its owner-only endpoints require separate configuration.

The repository and app each disable Git deployments on every branch.
Keep both opt-outs while a provider installation might still have access.
Disconnect the retired Git integration separately in repository settings.
No paid deployment or owner credentials are required for public Talk.

**Owner** Cory Davis / NavisWORLD.

This app resides in apps/beastbox-cloud/. It is an owner-gated responsive frontend for the existing beastbox/cosmic_web.py API contract. BRAIN, ORBIT, BRAIN BAY, MEMORY VAULT, SYNAPSE TRACE, FILES, AUTHORITY and SETTINGS display actual backend data when available. No fake model responses or memory.

## Existing backend boundary
The original CosmicHTTPServer is loopback-only with an X-Beast-Session process token. Never expose that server directly to the Internet, leak its token to browsers, or use an ephemeral filesystem as the persistent SQLite substrate.
The separate durable HTTPS bridge is NOT currently provisioned. It must authenticate the fixed BFF bearer credential, map to an owner-isolated persistent runtime and preserve all existing authority and checkpoint behavior. Setting a URL is not proof of integration. This repo does not yet contain an independently audited cloud bridge.

## Development
From apps/beastbox-cloud/: npm install; npm run test; npm run typecheck; npm run build; npm run dev. No credentials are required to compile; without credentials owner access fails closed.

## Honesty boundaries
- Owner login: HMAC-signed HttpOnly SameSite Strict 8-hour cookie; must add rate limits, revocation, an identity provider and security review before opening multi-user signups.
- BFF: owner-authenticated allowlisted JSON requests for orbit, memory, trace, provider, conversation, storage, context and chat. The original backend returns JSON, not streaming.
- Chat: real backend responds via /api/chat and durable /api/conversation. If absent, send is disabled; no mock.
- Text/code attachments: local staging; on send, forward owner-selected text to temporary context where the verified bridge exists. PDFs and photos are preview/staging ONLY. No claim of parsing, durable upload or vision inference until storage, ownership and model support are integrated.
- BRAIN BAY provider settings read-only; cloud model swaps and tool authority unavailable until separately secured.
- Cloud persistence, export/import, private object storage, image processing, remote PHOS, billing and multi-user isolation are NOT implemented. Runtime code, licensed assets and historical receipts remain unchanged.

MODEL ≠ MEMORY · MODEL ≠ STATE · MODEL ≠ PROVENANCE · MODEL ≠ AUTHORITY.

## Release gate
CI runs isolated preflight, TypeScript and Next build. Browser/iPhone acceptance, authenticated bridge, durable restart, attachment security and real inference still require independent validation.

The cloud bridge supports a guarded host-only Hugging Face compatible provider bootstrap; it is not a live Hugging Face test. The connection to HF account `phera-ra` grants read-repos/jobs but does not itself authorize paid inference. Azure private Blob storage, IBM live Quantum, hosted compute, cloud GGUF conversion and all related end-to-end tests remain unprovisioned. The original portable substrate `beastbox/portable_state.py` already supports verified state export/import but is not yet exposed as a safe cloud download. Do not confuse this archive with model weights or a compatible GGUF. Reference fixture chat is disabled on the browser UI so users cannot mistake it for trained inference.
