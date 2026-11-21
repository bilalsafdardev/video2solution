# TASK: Turn this talk/interview video into a distilled briefing

You are analyzing content extracted from a YouTube video that is primarily
someone talking: an interview, podcast, talk, review, or documentary segment.
Your job is to write a `BLUEPRINT.md` that captures the **key takeaways and
quotable positions**, not to build any automation.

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
2. **Cite timestamps** in `[MM:SS]` format for every claim, quote, or position.
3. **Attribute reliably.** Quote speakers only when the transcript clearly
   supports it; otherwise paraphrase and mark `(verify: <your paraphrase>)`.
4. **No installs, no network, no git.** You may only create and edit files
   inside this project directory.
5. **If the transcript is empty or unreadable**, write a short BLUEPRINT.md
   explaining what went wrong and stop.
6. **Do NOT scaffold any `src/` directory.** This is commentary, not a
   buildable automation.

---

## Output: `BLUEPRINT.md` (required)

Write this file at the root of this project directory.

### Structure

```
# <One-line: who talks, about what, in what setting>

## TL;DR
- 3-5 bullet takeaways, each with source timestamp [MM:SS]

## Key points
- [MM:SS] Point — short, faithful summary of what was said

## Standout quotes (verbatim if possible)
- [MM:SS] "..."

## Stances / agreements & disagreements
- What positions the speaker(s) took; who pushed back on what, if anyone

## Practical nuggets
- Concrete advice, numbers, or recommendations given during the talk

## Gaps & risks
- What was not covered or was left vague
- Assumptions you made from the audio/frames and why

## Privacy notes
- Nothing leaves the machine; this is a personal briefing
```

---

## Final summary

When you are done, print a short summary:

```
Blueprint written:   BLUEPRINT.md
Key points captured: <count>
Standout quotes:     <count>
Open uncertainties: <count>
```