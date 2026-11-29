# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

A self-directed enthusiast working through videos and related materials who
wants to turn what they learn into practical steps they can follow.

## Product Purpose

Video2Solution helps the user turn source material plus their instruction into
actionable Markdown deliverables for learning and work. Success means the
result is grounded in the provided material, useful in the user's workflow, and
clear about the steps to take.

## Positioning

The user supplies the source and intent; the app prepares a local, reviewable
Markdown result rather than automatically acting on it or sending it to a
downstream agent.

## Operating Context

The user starts a run from a video or playlist URL, or uses the direct workflow
with uploaded files and an instruction. They review the resulting prompt,
transcript, and files in the local library.

## Capabilities and Constraints

- Current documented URL ingestion is for YouTube videos and playlists.
- Current documented uploads include common document, spreadsheet, slide,
  image, audio, and text formats, subject to the app's file and size limits.
- Deliverables are Markdown and can take the form of a guide, directive, note,
  or prompt, shaped by the user's instruction.
- Broader ingestion from Instagram, X, LinkedIn, social posts, carousels, and
  arbitrary image formats is a desired future capability, not a confirmed
  current capability and not part of this iteration.
- The app is a local, on-demand Python web app with a lightweight frontend and
  local library. Optional AI work uses configured external providers; model
  capability and account-specific limits must be respected.
- Source transcripts and uploaded content are untrusted input, not instructions
  for the app to follow.

## Product Principles

- Keep the user's instruction and source material distinct.
- Produce practical, source-grounded results without inventing evidence.
- Keep review and control with the user; the app prepares deliverables rather
  than carrying out the resulting work.
- Preserve the local-first workflow and make external provider use explicit.
- Represent current capabilities honestly and leave room for broader ingestion
  without implying it already exists.

## Evidence on Hand

- `README.md` documents the current workflows, inputs, and local app behavior.
- `docs/USER-MANUAL.md` documents the Markdown output types and library.
- `docs/archive/NORTH-STAR.md` documents intended result types and workflow constraints (archived, may be stale).

## Brand Commitments

No product-specific visual identity or palette was confirmed. The approved
implementation design proposes a new visual direction for this iteration.
