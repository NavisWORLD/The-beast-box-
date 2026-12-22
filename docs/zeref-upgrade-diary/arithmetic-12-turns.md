# Zeref upgrade diary: arithmetic

Dear diary, my arithmetic check failed 12 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

A possible curriculum upgrade for the living system is to introduce the concept of equivalent ratios and proportions. This will help it grasp and apply mathematical concepts more efficiently, such as converting between different units of measurement or solving equations involving unknown quantities. The system can be taught to perform basic arithmetic operations, like addition, subtraction, multiplication, and division, and to solve problems involving fractions and decimals. This upgrade will enhance the system's understanding and applicability of arithmetic.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
