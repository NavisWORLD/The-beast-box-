# Zeref upgrade diary: help_kindly

Dear diary, my help_kindly check failed 7 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a simple, one-dimensional curriculum upgrade:

"In the first year, focus on building foundational skills in [subject]. The goal is to develop a strong foundation, so we'll start with [key concepts]. In the second year, we'll expand on these skills, introducing [new concepts] and [related topics]. In the third year, we'll delve deeper into [specialized topics], and in the fourth year, we'll take it to the next level with [advanced topics]. This will help you develop a robust understanding of the subject and prepare you for the next phase of your learning journey."

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
