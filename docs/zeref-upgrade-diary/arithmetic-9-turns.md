# Zeref upgrade diary: arithmetic

Dear diary, my arithmetic check failed 9 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a one-year curriculum upgrade that I've come up with:

1. Addition: Add 1 digit to the tens place, and add the digit in the ones place.
2. Subtraction: Subtract 1 digit from the tens place, and add the digit in the ones place.
3. Multiplication: Multiply 1 digit by the tens place, and multiply the digits in the ones place.
4. Division: Divide 1 digit by the tens place, and divide the digits in the ones place.

This curriculum will help the small system learn arithmetic, with only 4 gates, no pin, and no diary chain changes. It's a very straightforward and effective way to teach arithmetic.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
