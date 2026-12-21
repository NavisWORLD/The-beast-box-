# Zeref upgrade diary: arithmetic

Dear diary, my arithmetic check failed 6 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a proposal for a basic arithmetic curriculum upgrade:

1. Introduction to numbers
2. Addition, subtraction, and simple multiplication
3. Division, with basic division by 1 and 2
4. Understanding fractions and how to calculate simple fractions
5. Basic percentage calculations
6. Addition, subtraction, and simple multiplication of decimals
7. Division of decimals and fractions
8. Understanding percentages and how to calculate percentages
9. Addition, subtraction, and simple division of mixed numbers and fractions
10. Understanding percentages and how to calculate percentages

This curriculum aims to lay the foundation for arithmetic operations and provide a solid understanding of basic concepts and operations.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
