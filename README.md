# video2solution

Paste a YouTube link (video or playlist) + optional instructions + optional documents
→ concepts → an end-to-end solution (working project, study pack, playbook, or briefing).

**Hermes is the brain.** Deterministic work (download, convert, status) lives in local
scripts; understanding and building are done by the Hermes agent via the bundled skill.
No opencode, no n8n, no new daemons.

- North-Star SOP: `~/Projects/test/Blueprint.md` (build phase) — the binding contract.
- Final home of this repo: `~/.hermes/plugins/video2solution/` (unified Hermes plugin:
  tools + REST backend + desktop page + skill).
- Knowledge library: `~/Projects/video2solution/library/` (one folder per item).
- Built solutions: `~/Projects/<project-name>/` (independent repos).

## Layout

```
plugin.yaml / __init__.py / schemas.py / tools.py   # Hermes plugin: 4 tools
dashboard/plugin_api.py                             # REST for the desktop page
desktop/plugin.js                                   # desktop UI page (sidebar "Video2Solution")
scripts/                                            # ingest engine, library/status helpers
skill/                                              # SKILL.md + track templates (references/)
legacy/                                             # archive of the old video2blueprint setup
tests/                                              # unit tests (handlers called directly)
```

## Ingest engine ladder (one transcript per item, never two)

1. Good English captions (manual > auto) — free, no API call
2. Decent native-language captions — free; Hermes reads natively
3. Groq whisper-large-v3 — original language (default) or English (translations endpoint)
4. voxtype (offline, English-only) — non-English offline is flagged, never garbled

Privacy labels: captions = fetched from YouTube, processed locally; groq = cloud audio
(free tier, docs state no training); local = fully offline.

## Status

Built + installed 2026-11-21. Plugin enabled (4 tools live), skill bundled as
`video2solution:workflow`, first end-to-end build verified (bash-100-demo, 9/9 tests).

## Pitfalls (learned during the build — do not regress)

- **Never name a plugin module `tools.py` / `schemas.py`** — the gateway process already
  owns a core `tools` module; plain imports resolve to core and registration silently
  fails. Use unique names + explicit-path `importlib` loading (see `__init__.py`).
  `hermes plugins doctor <id>` catches this; the isolated validator does NOT.
- **Groq (Cloudflare) rejects the default `Python-urllib` User-Agent** with error 1010.
  Always send a custom `User-Agent` header (see `groq_post`).
- Groq's translations endpoint requires `whisper-large-v3` (turbo cannot translate).
- Plugin tools/skills are frozen for an already-open session; verify new registrations
  with a fresh `hermes chat --oneshot` or after the gateway's live reload.
- The desktop half copies to `~/.hermes/desktop-plugins/` only on Rescan/restart/update —
  editing `desktop/plugin.js` in place needs Capabilities → Plugins → Rescan.
