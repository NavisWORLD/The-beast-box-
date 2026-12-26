# Zeref upgrade diary: arithmetic

Dear diary, my arithmetic check failed 14 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

1. Learn the basic addition facts: 1 + 1 = 2, 2 + 2 = 4, 3 + 3 = 6, 4 + 4 = 8.
2. Practice counting by 1s: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12.
3. Learn the basic subtraction facts: 10 - 1 = 9, 9 - 2 = 7, 8 - 3 = 5, 9 - 4 = 5, 10 - 5 = 5.
4. Practice counting by 2s: 2, 4, 6, 8, 10, 12,

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
