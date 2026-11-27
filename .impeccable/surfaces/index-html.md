---
version: 1
slug: "index-html"
primary_target: "index.html"
related_targets: ["app.js","style.scss","components/jobs.js","components/live.js","components/intake.js","components/reader.js"]
---

# Video2Solution app surface

Scope: the local app shell, New run intake, library, reader, and long-running job feedback. Mode: Operate.

Audience: a self-directed enthusiast turning video material into practical guides and procedures. The user chooses a YouTube video or playlist, supplies an instruction, and reviews a source-grounded Markdown result. Transcript timestamps and source files provide evidence. Keep current URL and upload capabilities truthful; social-post and image ingestion remain deferred. Preserve the local-first Python app and lightweight frontend.

## Direction contract

THESIS: Make the path from source evidence to usable steps legible; refuse a generic dashboard that hides the source behind status cards.

OWN-WORLD: Deep forest surfaces, bright field-green primary actions, teal focus and links, jade for active progress, amber for warnings, red for errors, and green only for completion. Use dense field-guide labels, clear full borders, tabular metadata, and no decorative gradients.

STORY: The visitor chooses a source and instruction, sees where processing stands, then reviews a practical result alongside its transcript and files.

FIRST VIEWPORT: Keep the utility header compact and the library as the main work area. Group source records into scan-friendly rows. Open New run as a right drawer with source, instruction, transcript engine, files, and options in that order; keep the run action at the bottom. Show active stage feedback in the header and keep timestamped evidence easy to inspect in the reader.

FORM: User-selected direction, “Practical field manual with source-to-step spine”; seed: 5d41da9cbe5c7139.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
