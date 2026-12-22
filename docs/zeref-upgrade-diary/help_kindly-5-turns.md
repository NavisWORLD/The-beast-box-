# Zeref upgrade diary: help_kindly

Dear diary, my help_kindly check failed 5 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

"1. Improve focus and attention span by engaging students in more interactive and immersive learning experiences.
2. Expand the curriculum to include real-world applications, hands-on experiments, and projects.
3. Increase the emphasis on critical thinking, problem-solving, and creativity.
4. Integrate multiple subjects, including language, science, and math, to provide a comprehensive learning experience.
5. Provide more individualized learning opportunities and personalized feedback to cater to diverse learning styles.
6. Introduce more interactive and engaging activities to keep students engaged and motivated.
7. Encourage peer-to-peer learning, collaboration, and teamwork to foster social skills and teamwork.
8. Incorporate assessments that reflect real-world scenarios and require students to apply their knowledge and skills in practical situations.
9. Provide resources for self-directed learning and exploration, encouraging students to discover their interests and passions.
10. Offer support and guidance to help students stay on track and overcome challenges during the learning process."

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
