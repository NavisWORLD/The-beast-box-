# Zeref upgrade diary: recall

Dear diary, my recall check failed 61 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a simple, one-bordered curriculum upgrade:

1. **Bounded Learning**: Focus on a specific, well-defined task or skill, like "Understanding the Basics of Math" or "Practicing Addition". This helps the system learn and retain information more efficiently.

2. **Bounded Knowledge**: Limit the system's knowledge to a specific set of concepts or skills, such as "Understanding the Solar System" or "Practicing Basic Shapes". This prevents the system from becoming overwhelmed with too much information.

3. **Bounded Interactions**: Limit the number of interactions the system has with the user, such as "Practicing Addition" or "Understanding the Solar System". This helps the system learn and retain information more effectively.

4. **Bounded Feedback**: Provide feedback that is specific, timely, and relevant to the system's learning goals. This helps the system

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
