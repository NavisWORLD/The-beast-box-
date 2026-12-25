# Zeref upgrade diary: arithmetic

Dear diary, my arithmetic check failed 14 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a simple, one-step curriculum upgrade:

1. Learn addition: Add numbers from 1 to 10.
2. Learn subtraction: Subtract numbers from 10.
3. Learn multiplication: Multiply numbers from 1 to 10.
4. Learn division: Divide numbers from 1 to 10.

This upgrade focuses on basic arithmetic operations, making it easy for the small living system to learn and apply these skills.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
