# Zeref upgrade diary: arithmetic

Dear diary, my arithmetic check failed 4 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

1. Introduce basic counting sequences, such as 1-10, and practice counting items in their environment.
2. Provide exercises to help them develop quick mental math skills.
3. Encourage them to use the "Guess the Number" technique to approximate products and quotients.
4. Use manipulatives to help them visualize multiplication and division.
5. Incorporate games and activities that mimic real-world scenarios, making learning more engaging.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
