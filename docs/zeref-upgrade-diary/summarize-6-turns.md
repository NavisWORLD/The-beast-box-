# Zeref upgrade diary: summarize

Dear diary, my summarize check failed 6 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Bounded curriculum upgrade:

* Introduce a new "Summarize" skill that combines the "Summarize" skill with the "Identify" skill.
* Teach the "Summarize" skill by having students summarize a story or article.
* Introduce the "Identify" skill by having students identify the main idea of a story or article.
* Combine the two skills by having students summarize a story or article and then identify the main idea.
* Provide feedback on the students' work and help them improve their summarization skills.

This upgrade will help students develop their summarization skills, which will be useful in various subjects and real-life situations.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
