ARCHIVED 2026-11-29: historical, may be stale; the code is the source of truth.

# Video2Solution UI and Transcription Improvements

## Intent

Make the local-first video transcription app faster to use, more reliable during
long jobs, and easier to understand. The work should retain the lightweight
standalone stack while giving the interface a more distinctive visual identity.
The primary user is a self-directed enthusiast who wants source material turned
into practical steps and Markdown outputs (guide, directive, note, or prompt).

## Current constraints and evidence

- The app uses a Python server and scripts with a lightweight frontend; it has
  no frontend build step or runtime CDN. Keep it local-first and dependency-light.
- Current documented ingestion is YouTube video/playlist URLs plus uploaded
  files; output is Markdown shaped by the user's instruction. The user's wider
  goal includes social posts, carousels, and images from Instagram, X, LinkedIn,
  and other platforms, but that broader ingestion is explicitly deferred from
  this iteration.
- Existing visual guidance establishes a dark interface with a green accent.
  The selected direction is a broader visual refresh, not a framework rewrite.
- Groq model support and quotas vary by endpoint, model, and account. The docs
  distinguish `whisper-large-v3-turbo` transcription from
  `whisper-large-v3` translation support; published quota examples are not
  universal account limits.
- The current token reservation can wait indefinitely when a single request's
  estimated input and output exceed the configured TPM budget.
- Caption discovery may perform up to three sequential `yt-dlp` probes, each
  with a long timeout, despite metadata already being available.
- Parallel playlist jobs can update `records.json` through an unsynchronized
  read-modify-write.
- Job output is buffered until subprocess completion, limiting visible progress
  during long operations. Drawer focus behavior and refresh errors also need
  clearer handling.

## Goals

- Measure transcription stages before optimizing, and verify improvements
  against a repeatable, provider-independent workload where possible.
- Prevent impossible token reservations from hanging; make quota waits,
  provider throttling, and errors bounded and visible.
- Use a Groq model only for endpoints it supports; honor account/model limits,
  including provider retry guidance, without hardcoding generic quotas.
- Reduce unnecessary subtitle discovery work while retaining fallback behavior.
- Prevent concurrent playlist workers from losing record updates.
- Show useful progress and actionable failure states while jobs are running.
- Replace the current accent palette with a coherent, accessible color system
  and improve hierarchy, responsive behavior, drawer focus, and status clarity.
- Install the selected skills under `~/.agents/skills`, preserving their
  resources and license notices.

## Non-goals

- Replacing the standalone architecture with FastAPI, a frontend framework,
  microservices, a database, or a hosted service.
- Adding social-platform connectors, post/carousel extraction, or new OCR/image
  ingestion pathways in this iteration.
- Adding runtime dependencies unless measurement demonstrates that one is
  necessary and its benefit outweighs its maintenance cost.
- Assuming a Groq plan, universal rate limit, or guaranteed provider latency.
- Making live Groq requests or using private user media as a benchmark by
  default.
- Redesigning unrelated application flows or adding features that do not
  support transcription reliability, progress, or the requested visual refresh.

## Approaches considered

1. **Refine the existing dark/green identity.** Lowest visual risk, but would
   not deliver the broader palette change requested.
2. **Broader visual refresh with targeted backend improvements — selected.**
   Introduce a new visual system while preserving the local-first product and
   making focused changes to transcription pacing, job reliability, and
   progress UX. This addresses the requested design and speed improvements
   without adding architectural complexity.
3. **Framework or service rewrite.** Rejected: it adds deployment and
   maintenance costs without evidence that the present app needs that scale.

## Proposed visual direction

Refresh the primary app surfaces using a **midnight ink / cool slate foundation,
electric blue as the primary action, and restrained cyan for active progress**.
Use amber for warnings and red for errors; reserve success green for completed
states rather than general decoration. Maintain strong text contrast, visible
keyboard focus, consistent semantic tokens, and responsive layouts. Avoid
decorative gradients or color-only status indicators.

This is a proposal for approval, not a final visual asset. If the warmer
alternative is preferred, use **charcoal / muted plum with coral actions and
gold warnings**, preserving the same semantic status and accessibility rules.

## Functional scope

- **Transcription and Groq limits:** validate reservations against the applicable
  budget, avoid waiting forever for requests that cannot fit, and surface
  bounded throttling/retry behavior. Select transcription and translation
  models by endpoint capability; treat account-specific limits and
  `Retry-After` as authoritative when available.
- **Caption discovery:** use existing metadata to avoid redundant probes and
  preserve a clear fallback when captions cannot be found.
- **Playlist persistence:** serialize or otherwise safely coordinate record
  updates and ensure writes cannot leave partial JSON.
- **Job feedback:** expose incremental progress where available, retain a
  polling fallback, report refresh failures, and make errors actionable.
- **Interface:** apply the refreshed tokens to the app shell and key task
  surfaces; clarify running, completed, empty, and failed states; improve drawer
  focus entry/restoration and responsive behavior. Keep the current supported
  inputs clear in the UI and do not imply that deferred social-post or image
  ingestion is already available.

## Skill choices

- `impeccable` from `pbakaus/impeccable` (Apache-2.0): UI direction,
  accessibility, and visual validation.
- `software-architecture` from `magnus919/agent-skills` (MIT): architecture
  tradeoffs under the existing local-first constraints. Its role is design
  guidance; implementation remains in the project code.
- `python-profiling` from `fgmacedo/agent-skills` (MIT): measurement-led
  Python performance work, preferring standard-library tools before installing
  profilers.

The exact `backend-architecture-orchestrator` source could not be verified.
The discovered `production-readiness` skill is a launch-evidence gate, not a
transcription optimization skill, so it is not selected. These alternatives
will be installed only after this design is approved.

## Validation and boundaries

- Add focused tests for impossible token reservations, throttling behavior,
  concurrent record updates, and job progress/error delivery.
- Run existing targeted tests and appropriate project checks.
- Compare before/after timings for the relevant local stages; do not claim a
  speedup based only on code inspection.
- Do not call Groq or depend on account-specific quota values in tests.
- Browser-based mockups could not be shown because no Chrome/Edge runtime or
  extension is connected. The proposed visual direction is therefore provided
  textually for review.

## Approval boundary

Approval of this document authorizes the selected approach, the proposed visual
direction, installation of the three named skills, and implementation within
the scope above. No skills will be installed and no product code will be
changed before approval.
