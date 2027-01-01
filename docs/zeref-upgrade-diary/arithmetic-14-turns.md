# Zeref upgrade diary: arithmetic

Dear diary, my arithmetic check failed 14 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

1. Learn addition and subtraction by counting objects and using a counting board.
2. Practice counting and adding numbers from 1 to 10.
3. Learn subtraction by counting objects and using a counting board.
4. Practice counting and subtracting numbers from 1 to 10.
5. Learn addition and subtraction by counting objects and using a counting board.
6. Practice counting and adding numbers from 1 to 10.
7. Learn subtraction by counting objects and using a counting board.
8. Practice counting and subtracting numbers from 1 to 10.
9. Learn addition and subtraction by counting objects and using a counting board.
10. Practice counting and adding numbers from 1 to 10.
11. Learn subtraction by counting objects and using a counting board.
12. Practice counting and subtracting numbers

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
