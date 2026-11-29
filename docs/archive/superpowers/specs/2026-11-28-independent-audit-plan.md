ARCHIVED 2026-11-29: historical, may be stale; the code is the source of truth.

# Final plan: independent audit fixes (2026-11-28)

Sources: four fresh-context reviewers against http://127.0.0.1:8765/ (design, architecture, UX, a11y/perf).

## P0 — user-visible design
1. Give overlays depth: translucent plum scrim + lift shadow; distinguish primary, ready, failed and metadata from one shared tone.
2. Fix the header: single-line title, fixed 64px height, no desktop page scroll; mobile touch targets ≥40px with Manual/Trash in an overflow menu.
3. Restore legible empty groups with a short "None yet" + add action, without pushing rows below the fold.
4. Fix tags on selected rows, panel heading scale, helper colour, and make the Source leaf a distinct lifted sheet.
5. Clean labels: "Badge legend", "New topic group", Trash as danger outline, filter control aligned right.

## P0 — correctness from architecture/UX
6. Canonical group identity with aliases; rename an unregistered topic must cascade, not 404 or create junk.
7. Workflow-aware validation and focus; hide Workflow-A-only controls in B; `aria-busy` reflects running state.
8. Remove duplicate `newGroup` DOM id; lock background scroll behind drawers; remove the 10px mobile drawer offset.
9. Download headers use the registry display name; Source leaf falls back to instruction/attachments for document-only items.

## P1 — robustness
10. SIGTERM writes a cancelled state; error routing uses structured codes, not English substrings.
11. Rate limiter commits local budget only after shared reserve; daily waits end at local midnight.
12. Add end-to-end DOM/API assertions for the fixes above; keep Hallmark gate and full suite green.

Verification for every slice: targeted RED test where behavior changes, full suite, Hallmark gate, browser at 1440x900 and 390x844.
