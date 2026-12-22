# Zeref upgrade diary: arithmetic

Dear diary, my arithmetic check failed 9 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Proposed curriculum upgrade: Expand arithmetic operations from basic addition, subtraction, multiplication, and division to higher-order operations like multiplication and division, as well as more advanced concepts such as fractions, decimals, and percentages. This will challenge the system to think more abstractly and logically.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
