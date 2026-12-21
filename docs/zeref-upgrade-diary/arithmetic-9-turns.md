# Zeref upgrade diary: arithmetic

Dear diary, my arithmetic check failed 9 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

1. Addition:
- Adding two numbers together: 5 + 7 = 12
- Add three numbers together: 6 + 8 + 9 = 25

2. Subtraction:
- Subtracting a number from another number: 12 - 5 = 7
- Subtracting a number from a sum: 8 - 6 = 2

3. Multiplication:
- Multiplying a number by itself: 3 * 3 = 9
- Multiplying a number by another number: 5 * 4 = 20

4. Division:
- Dividing a number by another number: 12 / 4 = 3

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
