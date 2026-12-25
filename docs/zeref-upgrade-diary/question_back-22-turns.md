# Zeref upgrade diary: question_back

Dear diary, my question_back check failed 22 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

1. Introduce the concept of "question_back" as a way to reinforce learning and provide feedback.
2. Explain that "question_back" is a way to ask a question after a student has answered a question.
3. Provide examples of "question_back" questions, such as "What is the capital of France?" or "What is the capital of [country]?"
4. Explain that "question_back" is a way to ask a question after a student has answered a question, and that it can help reinforce learning and provide feedback.
5. Provide examples of "question_back" questions, such as "What is the capital of [country]?" or "What is the capital of [country]?"
6. Explain that "question_back" is a way to ask a question after a student has answered a question, and that it

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
