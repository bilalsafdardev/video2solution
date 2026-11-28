---
name: Video2Solution
description: A local acetate manual that turns source evidence into steps you can check.
colors:
  divider-board: "#450920"
  divider-board-deep: "#a53860"
  milk-paper: "#450920"
  paper-two: "#a53860"
  paper-three: "#da627d"
  acetate: "#a53860"
  ink: "#f9dbbd"
  muted-ink: "#ffa5ab"
  subtle-ink: "#da627d"
  hairline: "#a53860"
  hairline-strong: "#da627d"
  oxide: "#da627d"
  oxide-deep: "#ffa5ab"
  on-oxide: "#450920"
  focus-teal: "#ffa5ab"
  ready-green: "#a53860"
  errata-red: "#ff6b6b"
  index-ink: "#ffa5ab"
  scrim-soft: "rgba(69,9,32,.78)"
  lift: "rgba(69,9,32,.55)"
typography:
  body:
    fontFamily: "Segoe UI, Helvetica Neue, Arial, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Segoe UI, Helvetica Neue, Arial, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 650
    lineHeight: 1.3
  machine:
    fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.6
rounded:
  sm: "4px"
  md: "8px"
  lg: "12px"
spacing:
  0: "2px"
  1: "4px"
  2: "8px"
  3: "12px"
  4: "16px"
  5: "24px"
  6: "32px"
  7: "40px"
components:
  button-primary:
    backgroundColor: "{colors.oxide-deep}"
    textColor: "{colors.on-oxide}"
    rounded: "{rounded.sm}"
    padding: "12px 16px"
  button-secondary:
    backgroundColor: "{colors.milk-paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "8px 12px"
  input-text:
    backgroundColor: "{colors.milk-paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.sm}"
    padding: "12px"
  source-leaf:
    backgroundColor: "{colors.acetate}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "16px"
---

# Design System: Video2Solution

## Overview

**Creative North Star: "The acetate manual"**

A local tool for turning a source plus an instruction into a reviewable Markdown deliverable. The visual system treats every result as a page in a working manual: the source evidence is an acetate leaf that can be lifted over the instruction, so a claim can be checked against the line it came from. This is an Operate surface. Familiar controls stay familiar; the world contributes type, palette, density and one signature move only.

Plum board carries the top shell, rose paper carries the working sheet, blush marks the current section and active state, and errata red is reserved for failure. The library is a ruled sheet of rows, not a grid of cards. Depth comes from tone and hairline rules, with soft shadows only for overlays.

**Key Characteristics:**
- Every deliverable can be checked against actual source lines.
- Full hairline borders and a consistent 2/4/8/12/16/24px rhythm.
- Status colour is never used for metadata; metadata is outlined and quiet.

## Colors

The palette pairs a saturated divider board with milk paper and one oxide index colour.

### Primary
- **Divider Board** (`#450920`): top shell and sticky group heads. It marks the container, not a action.

### Secondary
- **Oxide Deep** (`#ffa5ab`): filled primary action, selected tab, current section. Oxide (`#da627d`) is the lighter index accent for focused and hovered states.

### Tertiary
- **Acetate** (`#a53860`): the source leaf, selected rows and hovered menu items. It always carries source text or selection.

### Neutral
- **Milk Paper** (`#450920`): working surface and body text ground.
- **Paper Two** (`#a53860`) and **Paper Three** (`#da627d`): raised controls and quiet wells.
- **Ink** (`#f9dbbd`): all primary type.
- **Muted Ink** (`#ffa5ab`) and **Subtle Ink** (`#da627d`): secondary copy and metadata.
- **Errata Red** (`#ff6b6b`): errors and destructive actions only; never used for metadata.
- **Hairline** (`#a53860`) and **Hairline Strong** (`#da627d`): complete borders and field edges.

### Named Rules
**The Leaf Rule.** Acetate is never decoration. It appears only where source text or selection is shown.

**The Errata Rule.** Errata red marks failure only. Queued and stopped states use muted ink, not red.

## Typography

**Body Font:** the one workhorse sans stack, with system fallbacks (no fetched display face).
**Label/Mono Font:** labels use the body face one step smaller; the mono face appears only on transcript lines in the source leaf.

**Character:** compact and utilitarian. Rank is carried by weight, reversal and hairline rules instead of a second type family.

### Hierarchy
- **Panel heading** (750, 20px, 1.3): reader and drawer titles.
- **Row title** (700, 16px, 1.3): library item names.
- **Body** (400, 16px, 1.55): helper copy, deliverable text; capped at 70ch.
- **Label** (650, 13px, 1.3, sentence case): tags, tabs, field labels and metadata. Untracked and never uppercased.

### Named Rules
**The One Voice Rule.** Every label is sentence case in the same face as the body. No tracked capitals, no small caps, no eyebrow.

## Layout

The library fills the work area; intake, reader, manual and trash open as right drawers. The top bar is a compact divider board; below it the working sheet holds a filter row followed by grouped, ruled rows. Desktop pages scroll only inside the library list. At 1100px and below, the library becomes a vertical scrolling surface and drawers fill the viewport width. At 600px and 420px the header compacts and status pills truncate instead of forcing horizontal overflow. Gutters are clipped, never hidden, at every width.

## Elevation & Depth

Surfaces are flat at rest and separated by full hairline borders and tonal steps. Soft offset shadows belong only to drawers, menus and dialogs. Focus rings are instant and drawn with `outline`, never with a transitioning border.

### Shadow Vocabulary
- **Drawer** (`0 24px 60px var(--color-scrim)`): overlay above the library.
- **Menu** (`0 16px 40px var(--color-scrim)`): floating action list.
- **Dialog** (`0 24px 60px var(--color-scrim)`): confirmation modal.

## Shapes

Controls use small 4px corners, grouped controls 8px, and panels 12px. Library rows are square-cornered ruled lines; pills and status badges use a full-pill silhouette. Borders are complete and visible, never one-sided stripes.

## Components

### Buttons
- **Shape:** 4px radius.
- **Primary:** oxide deep fill with on-oxide text, 12px by 16px padding; hover moves to ink.
- **Secondary:** milk paper with hairline stroke; hover steps to paper three.
- **Focus:** instant teal outline via `:focus-visible`.

### Chips and status badges
- **Metadata tags:** outlined hairline, subtle ink, sentence case.
- **Status badges:** solid state fill with a leading dot; queued and stopped are dashed outlines.

### Library rows
- **Style:** full-width ruled rows with a 2px leading state marker, not rounded cards.
- **State:** hover steps the paper tone; selected shows acetate with an oxide hairline; active takes an oxide border.

### Reader and Source leaf
- **Reader:** milk paper sheet with sentence-case tabs and a 70ch reading measure.
- **Source leaf:** acetate panel above the deliverable, holding timestamped transcript lines in the mono face. It opens from one button and closes on the same button or a new selection.

## Do's and Don'ts

### Do:
- **Do** keep the scrollbar inside the library list on desktop.
- **Do** use `overflow-x: clip` on `html` and `body`.
- **Do** show source lines in the leaf when claiming a deliverable is grounded.

### Don't:
- **Don't** use acetate as background decoration.
- **Don't** uppercase or letter-space labels.
- **Don't** use a wide soft shadow under a hairline-bordered resting surface.
- **Don't** imply capabilities the local app does not have.