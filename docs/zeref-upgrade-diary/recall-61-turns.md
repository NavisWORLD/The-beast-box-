# Zeref upgrade diary: recall

Dear diary, my recall check failed 61 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

1. Introduce the concept of a "Memory Bank" where the system can store and retrieve information.
2. Teach the system how to "remember" new information by using the "Memory Bank" to store it.
3. Show the system how to "recall" information by using the "Memory Bank" to retrieve it.
4. Introduce the concept of "Learning Paths" which are like a sequence of lessons that the system can follow to learn new information.
5. Teach the system how to "learn" new information by using the "Memory Bank" to store it and then "recall" it.
6. Show the system how to "remember" new information by using the "Memory Bank" to store it and then "recall" it.
7. Introduce the concept of "Feedback" which is like a checkmark that indicates the system has learned something

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
