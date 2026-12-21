# Zeref upgrade diary: recall

Dear diary, my recall check failed 6 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a one-sentence explanation of a simple curriculum upgrade:

1. Introduce a new feature that provides immediate feedback on recall practice.
2. Introduce a digital record to store notes and practice data.
3. Implement a digital calendar to schedule and review practice sessions.
4. Introduce a new AI assistant to provide instant feedback and guidance.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
