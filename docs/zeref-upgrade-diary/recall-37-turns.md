# Zeref upgrade diary: recall

Dear diary, my recall check failed 37 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

1. Create a new "Memory Lane" for students to revisit and learn from their past experiences. This could be a shared folder or a custom-built app.
2. Teach the students how to use a "Forgot Button" to easily forget things and avoid forgetting about things they've already learned.
3. Develop a "Forget Your Wrong Answers" function to help students quickly forget incorrect answers and practice recall.
4. Introduce a "Learn and Relate" feature to encourage students to relate new concepts to their existing knowledge, making learning more enjoyable and effective.
5. Implement a "Mnemonic" feature to help students remember key concepts or dates more easily.
6. Create a "Review Board" where students can see and review their notes, and can also share them with the class for peer review.
7. Develop a "Self-Reflection" feature to help students reflect on their learning progress and identify areas for improvement.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
