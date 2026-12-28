# Zeref upgrade diary: arithmetic

Dear diary, my arithmetic check failed 14 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

1. Learn the basic addition and subtraction operations (e.g., 1 + 1 = 2, 2 + 2 = 4)
2. Practice counting and basic addition and subtraction with objects (e.g., counting toys, counting fingers)
3. Learn to read and write numbers (e.g., 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
4. Learn to count and read numbers in different bases (e.g., 10, 11, 12)
5. Practice basic multiplication and division operations (e.g., 2 * 2 = 4, 4 * 2 = 8, 8 * 2 = 16)
6. Learn to read and write numbers

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
