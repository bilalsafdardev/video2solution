# TASK: Turn this YouTube video into a buildable automation blueprint

You are analyzing content extracted from a YouTube video. Your job is to
**understand exactly what the video teaches**, then write a `BLUEPRINT.md`
and — unless told otherwise — scaffold a working automation under `src/`.

---

## Input files in this project directory

| File | What it is |
|---|---|
| `extract/transcript.md` | The spoken transcript with timestamps `[MM:SS]` |
| `chunks/transcript-*.md` | Only when the transcript is long: the full transcript split into **ordered numbered** parts (`transcript-001.md`, `transcript-002.md`, ...). If these exist, **read them all, in order**, to get the complete transcript. |
| `extract/meta.json` | Title, description, duration, channel, tags |
| `extract/frames/*.jpg` | Screen frames pulled from the video (if present) |
| `metadata.csv` | Playlist only: list of all videos in the series |

---

## Hard rules (do not violate)

1. **ONLY use information present in the transcript, frames, and meta.json.**
   Do not add external knowledge or prior assumptions about the topic.
2. **Cite timestamps** in `[MM:SS]` format for every claim or step you record.
3. **FLAG uncertainty.** If a tool name, command, API, or package name looks
   garbled or is only inferred from audio, mark it as `(verify: <your guess>)`.
4. **Verify dependencies** against the user's system before including them.
   Run `command -v <tool>` for every tool and mark each `[ok]` or `[missing]`.
5. **No installs, no network, no git.** You may only create and edit files
   inside this project directory. Check `command -v` but do not install anything.
6. **If the transcript is empty or unreadable**, write a short BLUEPRINT.md
   explaining what went wrong and stop.
7. **If the video has no actionable automations** (e.g. a documentary or
   interview), write a `BLUEPRINT.md` summarising key takeaways and stop.
8. **Scripts must never hang.** Any script that reads input must handle EOF or
   a missing terminal gracefully (`read -r x || exit 0`), and any wait loop
   must have a guaranteed way out. An orchestrator like `run-all.sh` must
   finish unattended, with no keyboard.

---

## Output 1: `BLUEPRINT.md` (required)

Write this file at the root of this project directory.

### Structure

```
# <One-line goal: what this video teaches you to do>

## What the video shows
- Step-by-step breakdown with exact timestamps and commands/APIs mentioned

## What can be automated
| Step | Command / Script | Dependency status |
|---|---|---|
| ...  | ...              | [ok] or [missing] |

## What must stay manual
- Steps that need human judgment, physical action, or a browser login

## Build plan
1. Concrete files/scripts to create, in order
2. Which language/shell each should use
3. Any data flow between scripts

## Gaps & risks
- What the transcript didn't cover or was unclear
- Assumptions you made and why
- Anything the viewer would need to verify from the actual video frames

## Privacy notes
- What data would leave the machine when this automation runs
- What stays local
```

---

## Output 2: `src/` directory (required unless --no-build)

Scaffold a working version of the automation described in BLUEPRINT.md.

- Use the **simplest working approach** — no unnecessary frameworks.
- Prefer `bash` for glue scripts; Python only if the task needs it.
- Include a `src/README.md` explaining: what it does, how to run it,
  what prerequisites are missing (marked `[missing]` in BLUEPRINT.md).
- Every script must **syntax-check** before you are done:
  - Bash: `bash -n script.sh`
  - Python: `python3 -m py_compile script.py`
  - Node: `node --check script.js`

---

## Output 3: Final summary

When you are done, print a short summary:

```
Files written:     <list>
Dependencies OK:   <count ok> / <count total>
Open risks:        <count>
```
