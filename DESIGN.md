---
name: Video2Solution
description: A local field manual that turns source evidence into practical steps.
colors:
  background-ink: "#101814"
  surface-card: "#18231d"
  surface-raised: "#202e25"
  surface-hover: "#2a3b30"
  foreground: "#f4f1e8"
  muted: "#c4cec4"
  subtle: "#9aa99d"
  border: "#3a4b3f"
  border-strong: "#6c7d70"
  action-green: "#78b887"
  focus-teal: "#73d6c6"
  active-jade: "#24584d"
  completion-mint: "#6ee7b7"
  ready-green: "#28533a"
  warning-amber: "#e6aa54"
  error-clay: "#f09a87"
  failed-red: "#663a35"
typography:
  title:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, sans-serif"
    fontSize: "18px"
    fontWeight: 650
    lineHeight: 1.35
  body:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.6
  label:
    fontFamily: "IBM Plex Sans, system-ui, -apple-system, sans-serif"
    fontSize: "11px"
    fontWeight: 650
    lineHeight: 1.35
    letterSpacing: "0.1em"
rounded:
  sm: "6px"
  md: "10px"
  lg: "14px"
  pill: "99px"
spacing:
  "1": "4px"
  "2": "8px"
  "3": "12px"
  "4": "16px"
  "5": "24px"
  "6": "32px"
components:
  button-primary:
    backgroundColor: "{colors.action-green}"
    textColor: "#102016"
    rounded: "{rounded.md}"
    padding: "12px 16px"
    typography: "{typography.title}"
  button-secondary:
    backgroundColor: "{colors.surface-raised}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
    padding: "8px 12px"
    typography: "{typography.label}"
  input-text:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
    padding: "10px 12px"
    typography: "{typography.body}"
  panel:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.lg}"
    padding: "16px"
  status-active:
    backgroundColor: "{colors.active-jade}"
    textColor: "#d9f4ed"
    rounded: "{rounded.pill}"
    padding: "3px 9px 3px 7px"
    typography: "{typography.label}"
  metadata-tag:
    backgroundColor: "{colors.surface-card}"
    textColor: "{colors.subtle}"
    rounded: "{rounded.sm}"
    padding: "2px 7px"
    typography: "{typography.label}"
---

# Design System: Video2Solution

## Overview

**Creative North Star: “Practical field manual with source-to-step spine”**

Video2Solution is an Operate surface for turning a chosen source and instruction into a reviewable, practical Markdown result. The visual system makes the path from source evidence to usable steps legible: the library stays primary, while intake and reading open as focused drawers.

Deep forest ink and layered green surfaces reduce glare while preserving the field-manual character. Bright green actions, teal links, warm text, full borders, and clear state colors keep dense records scannable without decorative noise.

**Key Characteristics:**
- Source and result remain visibly connected.
- Strong borders and layered paper surfaces organize dense information.
- Color is reserved for actions, progress, warnings, errors, and completion.

## Colors

The palette pairs deep forest surfaces with bright field-green actions and restrained, semantically distinct status colors.

### Primary
- **Field Green** (`action-green`): Primary actions and selected filters.

### Secondary
- **Teal** (`focus-teal`): Links, timestamps, focus rings, and interaction accents.
- **Active Jade** (`active-jade`): In-progress work.

### Tertiary
- **Completion Mint** (`completion-mint`): Successful run feedback.
- **Ready Green** (`ready-green`): Completed library items.
- **Warning Amber** (`warning-amber`): Caution and active-item emphasis.
- **Error Clay** (`error-clay`): Destructive actions and inline errors.
- **Failed Red** (`failed-red`): Failed-item status badges.

### Neutral
- **Deep Forest Ink** (`background-ink`): Page and input backgrounds.
- **Forest Card** (`surface-card`), **Raised Evergreen** (`surface-raised`), and **Canopy Hover** (`surface-hover`): Panels and controls.
- **Warm Paper** (`foreground`): Primary text.
- **Mist** (`muted`) and **Sage** (`subtle`): Secondary copy and metadata.
- **Forest Border** (`border`) and **Strong Moss Border** (`border-strong`): Component borders and control outlines.

### Named Rules
**The State-Color Rule.** Bright green is for action, jade for active progress, amber for warnings, red for failure, and green for completion. Never make metadata tags look like status badges.

**The No-Gradient Rule.** Keep surfaces solid; use tone, borders, and purposeful shadows to express hierarchy.

## Typography

**Display Font:** None; the interface has no display-only face.
**Body Font:** IBM Plex Sans when available, with system sans-serif fallbacks.
**Label/Mono Font:** The same sans stack; use tabular numerals for counts and timestamps.

**Character:** Compact and utilitarian, with a clear difference between headings, body copy, and field labels. IBM Plex Sans is a preferred local font name, not a downloaded runtime dependency.

### Hierarchy
- **Headline** (650, 18px, 1.35): App and drawer headings.
- **Title** (650, 16px, 1.35): Library item names and section titles.
- **Body** (400, 14px, 1.6; 16px at narrower breakpoints): Instructions, helper copy, and general reading.
- **Label** (650, 11–12px, uppercase with 0.1em tracking for eyebrows): Compact metadata and field-group labels.
- **Reader text** (16px, 1.7, capped at 76ch): Transcript and deliverable content.

## Layout

The library occupies the full work area when no drawer is open. Intake, reader, manual, and trash use right-side drawers, preserving the underlying library context. Main content uses a 4/8 spacing rhythm and remains usable at 320px.

On wide screens, intake is capped at 400px and the reader at 620px; manual and trash drawers are capped at 760px. At 1100px and below, the library becomes a vertically scrolling surface and drawers fill the viewport width. At 600px and 420px, the header compacts and status pills truncate rather than forcing horizontal overflow.

## Elevation & Depth

Depth comes primarily from tonal forest layers and full borders. Soft shadows distinguish floating menus, dialogs, drawers, and hovered rows; they do not replace the border system. Motion is brief and reduced for users who request reduced motion.

### Shadow Vocabulary
- **Hovered row** (`0 10px 24px #0009`): Subtle lift on pointer hover.
- **Floating menu** (`0 16px 40px #0009`): Separates an open action menu from the library.
- **Drawer and modal** (`0 24px 60px #000b`): Marks a focused overlay above the underlying work area.

## Shapes

Controls use gently rounded corners (6px small, 10px medium); panels use a larger 14px radius. Status and count pills use a full pill silhouette. Borders are complete and visible, not limited to a decorative leading edge.

## Components

### Buttons
- **Shape:** Rounded medium corners (10px).
- **Primary:** Bright Field Green with dark-ink text; the full-width workflow action uses 12px by 16px padding.
- **Secondary:** Raised forest with warm-paper text and a clear border.
- **Hover / Focus:** Hover increases surface contrast; keyboard focus uses a distinct teal outline.
- **Motion:** Short, property-specific transitions; reduced-motion preferences are honored.

### Chips
- **Style:** Metadata tags are small, outlined, and muted; status badges use solid fills and a state dot.
- **State:** Selected filters use the action accent. Active, ready, failed, and stopped states remain distinguishable without relying on text alone.

### Cards / Containers
- **Corner Style:** 14px panels and 10px library rows.
- **Background:** Forest surfaces step up from the page background.
- **Shadow Strategy:** Borders define resting containers; shadows are reserved for hover and overlays.
- **Border:** Full 1px stroke.
- **Internal Padding:** 16px standard panel padding, with 12px compact rows.

### Inputs / Fields
- **Style:** Dark input surface, strong border, and 10px corners.
- **Focus:** Cyan border plus the visible keyboard outline.
- **Error / Disabled:** Inline errors use the error color; disabled controls lower opacity and keep their layout.

### Navigation
- **Style:** A compact utility header and filterable, grouped library. Group and tab controls use semantic buttons and expose expanded/selected state.
- **Responsive:** The header compresses on narrow screens; drawer navigation keeps its close control reachable.

### Job Status
- **Style:** A compact header status reports the current stage; library badges distinguish queued, active, ready, failed, and stopped items.
- **Behavior:** Refresh and stream fallback errors remain visible instead of disappearing silently.

## Do's and Don'ts

### Do:
- **Do** keep the library as the main work area and use drawers for intake and reading.
- **Do** keep status badges solid and metadata tags outlined.
- **Do** reserve green for completion and ready states.
- **Do** show keyboard focus, reduce motion when requested, and keep long user content wrapped.

### Don't:
- **Don't** use decorative gradients or use the same style for metadata and status.
- **Don't** imply support for deferred social-post or image-ingestion workflows.
- **Don't** let overlays obscure keyboard focus or allow their scroll gestures to leak to the page behind them.
