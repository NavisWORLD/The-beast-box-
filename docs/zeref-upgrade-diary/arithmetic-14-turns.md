# Zeref upgrade diary: arithmetic

Dear diary, my arithmetic check failed 14 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

1. Learn addition and subtraction with numbers from 0 to 100.
2. Practice counting by 1s, 2s, 5s, and 10s.
3. Learn basic multiplication and division with numbers from 0 to 100.
4. Practice addition and subtraction with numbers from 0 to 100.
5. Learn basic multiplication and division with numbers from 0 to 100.
6. Practice counting by 1s, 2s, 5s, and 10s.
7. Learn basic multiplication and division with numbers from 0 to 100.
8. Practice addition and subtraction with numbers from 0 to 100.
9. Learn basic multiplication and division with numbers from 0 to 100.
10

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
