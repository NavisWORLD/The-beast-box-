# Zeref upgrade diary: summarize

Dear diary, my summarize check failed 3 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Bounded curriculum upgrade:

"1. Summarize without cutting or adding. This enhances understanding and reduces distractions.
2. Provide immediate feedback with clear and specific examples. It helps reinforce learning.
3. Use active learning strategies, such as asking questions and role-playing.
4. Encourage peer-to-peer learning to foster a sense of community and social learning.
5. Use visual aids like diagrams, charts, and mind maps to facilitate learning.
6. Assess learning through quizzes, tests, and discussions.
7. Engage the student in the activity through hands-on and interactive methods.
8. Use a variety of teaching methods to keep the student engaged.
9. Provide individualized feedback based on the student's learning style.
10. Provide opportunities for reflection and self-assessment.
11. Implement technology tools, like learning management systems and adaptive learning software, to enhance learning.
12. Celebrate student progress and achievements to maintain motivation."

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
