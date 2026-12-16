# Zeref lessons 007: prime numbers

This pack contains twelve short, authored teaching pairs introducing prime and composite numbers, positive divisors, even-prime exception, and a simple divisibility check.

- Training candidates: `dialogue.jsonl`.
- Separate transfer prompts: `heldout.jsonl`. These are not included by the training corpus builder.
- Training mix cap: 5% of the final chat mix, with no repeat multiplier.
- Provenance: assistant-authored teaching examples for this repository change, not live Zeref output and not external-teacher output.
- Validation: `tests/test_zeref_prime_lessons_007.py` checks arithmetic, uniqueness, and training/held-out separation.

These rows make information available to the next approved training cycle. They do not themselves update the pinned checkpoint or establish that Zeref learned the material. A candidate must still train, pass existing held-out and retention gates, and go through the separate reviewed promotion process.
