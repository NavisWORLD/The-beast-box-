# Zeref upgrade diary: summarize

Dear diary, my summarize check failed 3 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

1. Start with a simple list (20-30 sentences) of all the items you'd like the system to summarize (e.g., 100 items)
2. Divide into sections or batches of 20-25 sentences each
3. Teach the system to summarize each section individually (in batches) and let it learn the task
4. Repeat this process for each section of items until the system can summarize all items in batches
5. Gradually reduce the batch size as the system learns the task better

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
