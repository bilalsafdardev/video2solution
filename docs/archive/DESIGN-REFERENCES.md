ARCHIVED 2026-11-29: historical, may be stale; the code is the source of truth.

# Design references used — video2solution

Date: 2026-11-22. Scope: this project only.

## MCP status

Both design-reference MCPs were configured but disabled in this profile. They were
enabled with `manage_connections enable` and are now callable:

- **Screenrove** — free, no account. Used as the primary visual reference.
- **Refcat** — the initial search mostly returned locked results. A later Slite capture was unlocked and used for structure. No upgrade, API key purchase, or paid export was made.

## Screenrove references

| Reference | Captured | What we took |
|---|---|---|
| Kommodo — *Library with example videos* (`kommodo-library-first`) | 2026-11-15 | Content-type sidebar with counts, active green accent, compact status/tag pills, grouped library content, clear selected-row tint. Source: https://screenrove.com/kommodo/flows#kommodo-library-first |
| Neon — *Project dashboard / Branch overview* (`neon-dashboard`) | 2026-10-21 | Three-panel scope/workspace/inspector hierarchy, breadcrumb-style context, key-value metadata in the right panel, contextual actions near the affected section. Source: https://screenrove.com/neon/flows#neon-dashboard |
| Linear — measured product design guide | 2026-09-20 | Free Inter + free Fira Code fallback thinking; 8px compact control radius; dense toolbars and status-grouped rows. Kept our system font fallback stack (no runtime network font fetch). |
| Glasp — *PDF reader* (via `check_my_ui`) | 2026-10-22 | Three-pane reading layout with tabbed right panel — matches our Prompt / Transcript / Files reader. |
| GitBook — *Set up your local workflow* (via `check_my_ui`) | captured in Screenrove | Spinner → green "ready" outcome pattern; informs status feedback wording. |
| Screenrove `suggest_polish` | 2026-11-22 | Accordion chevron rotation, panel reveal motion, and inline validation on first blur. |

## Refcat references

| Result | Outcome |
|---|---|
| Search: dark developer dashboard / library / status badges | Returned mostly *Switching to dark mode* flows (WorkOS, Amie, Dovetail) with `locked: true`. |
| Dovetail dark-mode list screen | `get_screen` returned metadata only: `lockedReason: pro_required`. No image/structure available. |
| `export_design_system` | Not called — it costs model spend and one monthly export. User approval would be required. |

Conclusion: Screenrove provided the usable visual references. Refcat's first search was
mostly locked, but a later Slite screen was unlocked and used only as a hierarchy reference.
No paid action was taken.

## Applied to the project

| Change | Source |
|---|---|
| Kept one green accent for primary action / active state | Kommodo, Neon |
| Category disclosure count pills | Kommodo content-type counts |
| Selected row tint + left marker | Kommodo selected state, Neon active nav |
| Reader tabs + long-text pane | Glasp three-pane reader |
| Chevron rotation on disclosure | Screenrove accordion motion |
| Panel reveal on reader tab/content change | Screenrove tabs/panel motion |
| Inline validation on first blur | Screenrove inline-validation suggestion |
| System sans for transcript/document prose | Replaced the earlier monospace choice; uses local system fonts (no network font dependency). |

## Not applied

- No licensed fonts downloaded or embedded (Maison Neue, Berkeley Mono).
- No Google Fonts runtime import (app stays local/offline).
- No paid Refcat export or upgrade.
- No new page type outside the approved three-panel tool.

## Verification

- JS syntax: `node --input-type=module --check` on `app.js` + `components/*.js` → OK.
- Python syntax: `python3 -m py_compile server.py scripts/*.py` → OK.
- `style.css` copied from `style.scss` and confirmed with `cmp -s`.
- Browser DOM checks on the existing local server: disclosures, grouped course rows,
  `+n` tag menu, select overflow, 375px no horizontal overflow.
- Backend stage values verified by direct `vslib.list_items()` import. The running
  server must be restarted to pick up changed Python modules; static assets update
  on hard reload.

## 2026-11-22 — implementation follow-up

### Screenrove

| Reference | Retrieved / capture date | Source | Applied |
|---|---|---|---|
| Kommodo — Library: Videos (`kommodo-product-library`) | Retrieved 2026-11-22; archive capture date not exposed | https://screenrove.com/kommodo/product/kommodo-product-library | Kept the focus on content categories, clear search/filter controls, and compact library rows. |
| Feedly — Today (`feedly-product-today`) | Retrieved 2026-11-22; archive capture date not exposed | https://screenrove.com/feedly/product/feedly-product-today | Used readable grouped rows and calmer text hierarchy as a guide for the dense library. |

### Refcat

| Reference | Captured | Source | Outcome |
|---|---|---|---|
| Slite — Changing a doc owner | 2025-01-01 | Refcat screen `82f4574c-7334-4659-b3c1-0de69da9a632__edfa424a-d4b3-435f-8b59-5bb35300972f__a97dc1c6-2f4c-4979-812e-001bff715419__f6bd2ba2-3106-4225-b719-04640c8f0394` (catalog record; canonical page URL not returned); unlocked | Used its status-summary + structured-list idea as a hierarchy reference; did not copy its light palette. |
| Other top search results | Date not recorded | Refcat library search | Mostly locked; no paid unlock or export used. |

### Context7

Retrieved 2026-11-22 via Context7: [CPython `http.server`](https://docs.python.org/3/library/http.server.html). Its path-resolution documentation warns that symlinks can expose files outside the served directory. This informed a narrow static-asset allowlist and resolved-path checks for item files and document conversions.

### Applied and rejected

- Applied: reader prose now uses a system sans font rather than monospace; video and document rows are native buttons for keyboard access; static routes serve only app assets; document text uses a dedicated API route.
- Kept: the existing dark tokens and green primary action. The reference screenshots use light themes, so their colors were not copied.
- Rejected: licensed fonts, paid Refcat unlock/export, and optional sound effects.
