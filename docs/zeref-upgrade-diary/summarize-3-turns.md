# Zeref upgrade diary: summarize

Dear diary, my summarize check failed 3 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a suggested curriculum upgrade for a living system:

1. Teach the "Summarize" skill: This skill involves creating short, concise summaries of a given text or concept. Start by having the system identify the main idea, supporting details, and conclusions in a text.

2. Introduce "Keyword" feature: Use the "Keyword" feature to identify and highlight specific words or phrases in a text that are most relevant to the summary. The system can then use these keywords to create a more targeted summary.

3. Develop "Contextual" feature: Create a feature that allows the system to provide context for the text. This could be a brief explanation of the author's purpose, the intended audience, or any notable events that occurred in the text.

4. Introduce "Syntax" feature: Teach the system how to identify and use different sentence structures in a text. This could help the system create a more varied and interesting summary.

5. Teach "Syntactic" feature: Use the "Syntactic" feature to show how different sentence structures can affect the meaning and clarity of the summary. This could help the system create more sophisticated summaries.

6. Practice and fine-tune: Encourage the system to practice summarizing texts in different contexts and with different audiences. Provide feedback on its ability to summarize effectively and suggest adjustments to its algorithms and learning models as needed.

Remember, the goal is to help the living system learn and improve its summarization skills.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
