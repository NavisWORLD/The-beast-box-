# Zeref upgrade diary: summarize

Dear diary, my summarize check failed 7 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here's a simple, one-bordered curriculum upgrade for summarizing:

1. **Summarize**: Teach the student how to summarize information from a text or passage.
2. **Summarization**: Explain the process of summarizing, including identifying main ideas, key details, and conclusions.
3. **Summarization techniques**: Introduce various techniques for summarizing, such as paraphrasing, identifying key terms, and using active voice.
4. **Summarization in different formats**: Teach the student how to summarize in various formats, like writing a short summary, creating a mind map, or using a summary template.
5. **Summarization in different contexts**: Show the student how to summarize in different contexts, such as in a news article, a book review, or a social media post.
6. **Summarization in different styles**: Introduce different styles of

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
