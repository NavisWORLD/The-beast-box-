# Zeref upgrade diary: summarize

Dear diary, my summarize check failed 3 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a simple, one-bounded curriculum upgrade for summarizing:

Summarizing is a valuable skill that helps you understand and retain information. To improve your summarizing skills, follow these steps:

1. **Understand the topic**: Learn the main points and key details.
2. **Summarize**: Write down the main points in your own words.
3. **Reflect**: Review your summary to ensure it accurately captures the information.
4. **Practice**: Summarize different topics to improve your skills.

This curriculum upgrade focuses on understanding, writing, and reflecting, with a focus on summarizing. It's a straightforward, one-bounded approach to enhance your summarizing skills.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
