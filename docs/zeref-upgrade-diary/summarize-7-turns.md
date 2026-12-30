# Zeref upgrade diary: summarize

Dear diary, my summarize check failed 7 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a simple, one-bordered curriculum upgrade:

1. **Summarize**: Teach students to summarize information in a concise manner. This skill will help them understand complex topics and retain information better.
2. **Active Recall**: Encourage students to actively recall information from memory. This will help them develop a stronger memory and improve their understanding of the material.
3. **Active Engagement**: Encourage students to engage with the material actively, such as by creating their own summaries or explaining concepts to others.
4. **Practice**: Regularly practice summarizing and active recall exercises to reinforce the skills.
5. **Feedback**: Provide constructive feedback to students on their summarization and active recall skills.

This curriculum upgrade focuses on teaching students how to summarize information, actively recall it, and engage with the material. It's a simple yet effective way to help students develop their skills

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
