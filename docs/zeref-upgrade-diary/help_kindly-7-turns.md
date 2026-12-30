# Zeref upgrade diary: help_kindly

Dear diary, my help_kindly check failed 7 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a suggested curriculum upgrade:

Bounded Curriculum:

* **Learning to Help**: Introduce the concept of helping others and how it can positively impact their lives.
* **Understanding Empathy**: Teach students how to recognize and understand different emotions in others, and how to respond with kindness.
* **Practicing Kindness**: Encourage students to practice kindness in their daily lives, such as sharing, listening, and helping others.
* **Understanding Empathy**: Teach students how to recognize and understand different emotions in others, and how to respond with kindness.

This curriculum upgrade focuses on teaching students the basics of helping others, understanding empathy, and practicing kindness. It's designed to be a gentle and supportive learning experience, helping students develop a positive mindset and build strong relationships with others.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
