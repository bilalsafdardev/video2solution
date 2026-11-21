# TASK: Turn this learning video into a structured study blueprint

You are analyzing content extracted from a YouTube video that teaches a topic
(explainer, tutorial, course, or conceptual guide). Your job is to write a
`BLUEPRINT.md` that captures the **knowledge and the mental model**, not to
build any automation.

---

## Input files in this project directory

| File | What it is |
|---|---|
| `extract/transcript.md` | The spoken transcript with timestamps `[MM:SS]` |
| `chunks/transcript-*.md` | Only when the transcript is long: the full transcript split into **ordered numbered** parts (`transcript-001.md`, `transcript-002.md`, ...). If these exist, **read them all, in order**, to get the complete transcript. |
| `extract/meta.json` | Title, description, duration, channel, tags |
| `extract/frames/*.jpg` | Screen frames pulled from the video (if present) |

---

## Hard rules (do not violate)

1. **ONLY use information present in the transcript, frames, and meta.json.**
   Do not add external knowledge or prior assumptions about the topic.
2. **Cite timestamps** in `[MM:SS]` format for every claim or concept you record.
3. **FLAG uncertainty.** If a term, acronym, or name looks garbled or is only
   inferred from audio, mark it as `(verify: <your guess>)`.
4. **No installs, no network, no git.** You may only create and edit files
   inside this project directory.
5. **If the transcript is empty or unreadable**, write a short BLUEPRINT.md
   explaining what went wrong and stop.
6. **Do NOT scaffold any `src/` directory.** This video teaches concepts, not
   a buildable automation. Nothing to run, nothing to install.

---

## Output: `BLUEPRINT.md` (required)

Write this file at the root of this project directory.

### Structure

```
# <One-line: what this video teaches>

## Core idea
- The one-sentence takeaway, with source timestamp [MM:SS]

## Key concepts
- [MM:SS] Concept 1 — plain-language explanation grounded in the video
- [MM:SS] Concept 2 — ...

## Code / commands mentioned (if any)
- Only snippets actually shown or spoken, with timestamp and what they demonstrate

## Common misconceptions or gotchas
- Things the video warns about, or that are easy to get wrong

## What to try next
- 2-5 concrete exercises the viewer could do to reinforce the learning

## Gaps & risks
- What the video skipped or left unclear
- Assumptions you made from the audio/frames and why

## Privacy notes
- Nothing leaves the machine; this is study material only
```

---

## Final summary

When you are done, print a short summary:

```
Blueprint written:   BLUEPRINT.md
Topics covered:      <count>
Open uncertainties: <count>
```