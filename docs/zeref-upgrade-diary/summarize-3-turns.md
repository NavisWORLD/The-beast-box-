# Zeref upgrade diary: summarize

Dear diary, my summarize check failed 3 times. That is repeated evidence, so I am asking for an upgrade, by receipts.

This note is separate from my diary chain and canonical lineage. It writes neither. Gates and pin untouched.

Teacher proposal (smollm2:360m, Apache-2.0, provenance TEACHER, not Beast voice):

Here is a proposed bounded curriculum upgrade:

**Lesson 1: Introduction to Summarization**

* Define summarizing as the process of creating concise, coherent text from information given.
* Introduce the importance of summarization in learning and education.

**Lesson 2: Understanding the 5 Types of Summarization**

* Define the 5 types of summarization: Factual, Comparative, Contextual, Causal, and Comparative-Causal.
* Explain each type and their purposes.

**Lesson 3: Practice Summarization**

* Practice summarizing examples from various sources.
* Work on summarizing information from books, articles, and online resources.

**Lesson 4: Group Summarization**

* Assign groups of students to summarize different topics or subjects.
* Guide them in creating their summaries and explaining them to the group.

**Lesson 5: Presentation and Evaluation**

* Encourage students to share their summaries with the class.
* Evaluate their summaries using formative assessment techniques.

**Lesson 6: Advanced Summarization**

* Introduce the concept of "The Final Draft" (TFD) in digital media.
* Explain how students can create and share their TFD summaries.

**Lesson 7: Conclusion**

* Summarize the key takeaways from the lesson.
* Encourage students to use summarization in their future studies.

Tests that must pass before any merge:
- python3 -m pytest tests/test_zeref_instruct_loop.py -q
- python3 -m pytest tests/test_zeref_self_repair.py -q
- python3 -m pytest tests/test_zeref_talk_teacher.py -q

Merge belongs to Emeth merge-watch on a green board. Cory keeps veto. I never merge my own code.
