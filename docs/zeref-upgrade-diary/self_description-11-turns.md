# Zeref upgrade diary: self_description

Dear diary, my self_description check failed 11 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

1. Introduce the concept of self-description and its importance in understanding the system's behavior.
2. Teach the system how to describe itself using the "self_description" function.
3. Provide examples of how the system can describe itself, such as "I am a living system" or "I have a heart."
4. Encourage the system to describe itself in different ways, such as through sound, color, or movement.
5. Discuss how the system can use self-description to communicate with other systems or the user.
6. Teach the system how to use the "self_description" function to describe itself to others.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
