# Zeref upgrade diary: question_back

Dear diary, my question_back check failed 9 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a simple, one-dimensional curriculum upgrade:

"Question_Back:
- The student asks a series of related questions about the given topic.
- Each question is answered using the student's knowledge from the previous question.
- The answers are then used to create a new question based on the current topic.
- The new question is answered using the student's knowledge, and so on.

Example:
Question: "What is the capital of France?"
Answer: "Paris"
Answer: "Paris"
Question: "What is the capital of the United States?"
Answer: "Washington, D.C."
Question: "What is the capital of France and the United States?"
Answer: "Washington, D.C."

Each question is a single, sequential inquiry that helps the student deepen their knowledge. It helps them build a chain of knowledge and gradually lead them to new questions.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
