# Zeref upgrade diary: arithmetic

Dear diary, my arithmetic check failed 13 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

1. Addition: 1 + 2 = 3
2. Subtraction: 3 - 2 = 1
3. Multiplication: 1 * 2 = 2
4. Division: 2 ÷ 2 = 1
5. Fractions: 1/2 + 1/4 = 3/4
6. Decimals: 1.5 + 1.2 = 2.7
7. Percentages: 10% of 100 = 10
8. Time: 1 hour + 1 minute = 11 minutes
9. Money: 1 dollar + 1 penny = 11 cents
10. Basic Operations: 1 + 1 = 2
11. Basic Equations: 2 + 2 = 4
1

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
