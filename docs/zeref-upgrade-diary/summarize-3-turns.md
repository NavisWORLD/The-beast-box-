# Zeref upgrade diary: summarize

Dear diary, my summarize check failed 3 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a one-sentence proposal for a bounded curriculum upgrade:

"Introduce a new 'Summarize' skill that focuses on organizing and condensing information, using a simple, step-by-step approach, and leveraging the existing 'Pin' and 'Diary Chain' to facilitate learning."

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
