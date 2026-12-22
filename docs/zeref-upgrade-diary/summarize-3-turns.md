# Zeref upgrade diary: summarize

Dear diary, my summarize check failed 3 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's one proposed curriculum upgrade for summarizing, as a teaching AI:

1. **Summarize and Repeat** (10-15 minutes):
   - Students summarize a short paragraph or article within 10-15 minutes using active voice.
   - They summarize their own work at the same time.
   - Students give their own feedback and suggest others for improvement.

2. **Summarize and Repeat 2x/Day** (20-25 minutes):
   - Students summarize a paragraph or article every 20-25 minutes for a couple of days.
   - They summarize each day's material, and share feedback and suggestions.

3. **Summarize, Repeat, and Classify** (30-35 minutes):
   - Students summarize a paragraph or article, identify its main ideas, and categorize them into groups.
   - They summarize their own work and share their classifications with the class.
   - They discuss and classify their own summaries with others.

This curriculum upgrade will help students develop the skills to summarize and effectively communicate their understanding of a topic.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
