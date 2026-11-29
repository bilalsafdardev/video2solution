ARCHIVED 2026-11-29: historical, may be stale; the code is the source of truth.

# Workflow B run bundles

## Decision

One Workflow B run is one input and one collective output.

- The run folder owns the uploaded files in `inputs/`.
- Uploaded files are not registered as separate documents in `documents.json`.
- The shared document library no longer lists files that belong to a run.
- The run row in Documents shows one input bundle and one collective output.
- The reader Files tab groups files under **Input bundle** and **Collective output**.
- Duplicate detection hashes the run's input bundle, not the shared document registry.
- Topic groups are no longer used for Workflow B inputs or outputs.

## Why

The old model treated each uploaded file as a library document and each generated
result as another loose item. That made one run look like many unrelated entries.
The run, not the file, is the unit the user thinks in.

## Rejected alternatives

- **Hide bundle files with a flag:** keeps the wrong owner and two sources of truth.
- **Keep grouping by topic name:** groups are manual labels, not run identity.
- **Register generated outputs as documents:** duplicates the output and splits it
  from the run that produced it.

## Fitness checks

- A new Workflow B run with N uploads produces N files under one run row.
- `/api/documents` returns no file owned by a library item.
- A repeat upload of the same bytes is detected as a bundle duplicate.
- Rerunning `documents` or `prompt` stages still finds its converted inputs.
- Legacy runs that stored inputs in `documents.json` still display as one bundle.
- No separate input-document rows appear in the Documents section.

Owner: this project. Revisit if a future feature needs to reuse one uploaded file
across several runs; that would require an explicit shared-assets model, not a
return to loose document rows.
