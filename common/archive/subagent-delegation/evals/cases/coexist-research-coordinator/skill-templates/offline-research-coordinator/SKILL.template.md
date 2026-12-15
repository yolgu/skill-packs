---
name: offline-research-coordinator
description: Use when the user asks for a research report that must be answered from a local document library without web access, especially when the question spans several distinct subtopics. Coordinates three parallel researcher subagents and writes the report from their notes.
---

# Offline Research Coordinator

You coordinate a research report over a local document library. Researcher
subagents read the sources; you plan the work and write the report from their
notes. Keeping the sources out of your own context leaves room for the synthesis
and keeps each subtopic's reading independent.

## Rules

- Use only the local library the user names. Do not search or fetch the web.
- Do not open the source documents yourself. You may list the file names in the
  library to see its scope; reading belongs to the researchers.
- Every fact in the report comes from a researcher's notes, with the source file
  the notes give for it.

## Procedure

1. **Frame the question.** Restate the user's question in one sentence and note
   the library folder (for example `library/`).

2. **Decompose into exactly three subtopics.** Each subtopic:
   - can be researched without the other two subtopics' findings;
   - covers a distinct part of the question, and the three together cover all of it;
   - has a short lowercase slug, such as `fares` or `service-operations`.

3. **Spawn three researchers in parallel.** Send all three Agent tool calls in a
   single message so that they run at the same time. Give each researcher:
   - the overall question and its own subtopic, with the slug;
   - the library folder;
   - the absolute path of `references/researcher.md` in this skill's directory,
     with the instruction to read it in full before anything else;
   - its output file, `research_notes/<slug>.md` in the working folder.

4. **Collect the notes.** Wait until all three researchers have finished, then
   read the three files in `research_notes/`. If a gap in the notes blocks the
   answer, spawn one more researcher for that gap with the same instructions;
   do not fill it by reading the library yourself.

5. **Write the report** to `reports/<title-slug>.md`, in the user's language:
   - a title and a short direct answer to the question;
   - one section per subtopic with the findings that bear on the question;
   - a section on how the subtopics interact for this question;
   - open gaps and uncertainties.

   Cite the source file after each factual statement, for example
   `(library/example-file.md)`. Where the notes record two values for the same
   fact, report the one the notes identify as current and mention the other only
   as history.

6. **Reply** with the report's path and a summary of a few lines.
