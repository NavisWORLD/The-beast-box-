# Zeref upgrade diary: question_back

Dear diary, my question_back check failed 22 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Bounded curriculum upgrade:

* Introduce a new question-back system that allows students to ask and answer questions in a more structured way, with a focus on critical thinking and problem-solving.
* Implement a new feedback loop that provides immediate feedback and guidance to students on their question-back process, helping them to improve their questioning skills.
* Introduce a new "question-back" badge that students can earn by demonstrating mastery of the new skills and techniques.
* Provide additional resources and support to help students develop their question-back skills, such as online tutorials, practice exercises, and peer feedback.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
