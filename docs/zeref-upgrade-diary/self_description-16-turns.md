# Zeref upgrade diary: self_description

Dear diary, my self_description check failed 16 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Bounded curriculum upgrade:

* Introduce a new self-description skill that allows the system to describe its own behavior and interactions.
* Use a simple, yet effective, self-description method that focuses on the system's actions and outputs.
* Provide a clear, concise, and easy-to-understand description of the system's behavior, including any relevant inputs or outputs.
* Emphasize the importance of consistency and accuracy in self-description, ensuring that the system's description aligns with its actual behavior.
* Encourage the system to use the self-description skill to improve its own performance and learn from its mistakes.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
