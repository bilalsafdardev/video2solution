# Track: study-pack (course / playlist rollup)

Per-video items keep their own tracks (usually study-notes). The playlist PARENT
gets `STUDY-PACK.md` once enough children are blueprint-ready:

```
# <Course title> — study pack

## What this course covers
- 3–5 sentences synthesizing the children's blueprints (cite child slugs)

## Learning path
1. Child title (slug) — why this order

## Cross-cutting concepts
- Ideas that repeat across videos, with child + [MM:SS] citations

## The one-page summary
- The whole course on one page, plain language

## Exercises / capstone
- 2–5 practice tasks; optional capstone build idea (only if the course is buildable —
  then suggest vs_set_track on the best child, don't auto-build)

## Gaps
- What the course never covered
```

Rules: synthesize ONLY from children's BLUEPRINT.md files (read them, don't re-watch).
Refresh INDEX.md counts via the ingest rollup. Parent itself has no transcript.
