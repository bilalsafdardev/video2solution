#!/usr/bin/env python3
"""S4 step (d): SQLite write path. D1: new instruction -> new versioned run.

The DB is authoritative; status.json is a write-through mirror for crash
recovery. A new instruction never overwrites an old run row: it chains a new
run with ``supersedes_run_id`` and points the previous version's deliverable at
its ``history/`` snapshot. A retry of the same instruction reuses the run.
"""
import os
from pathlib import Path

import migrate_to_sqlite as M
import store
import vslib as V

OUTPUT_FILES = ("GUIDE.md", "DIRECTIVE.md", "NOTE.md", "PROMPT.md")
DB_PATH = store.DB_PATH
PRESERVED_ROLES = ("input", "evidence")


def enabled():
    return os.environ.get("V2S_STORE", "").strip().lower() == "sqlite"


def _store():
    s = store.Store(DB_PATH)
    s.initialize()
    return s


def current_run_id(item):
    s = _store()
    try:
        slug = Path(item).name
        return s.get_meta("slug:" + slug) or store.id_from_key("run:" + slug)
    finally:
        s.close()


def _instruction(item, status):
    value = status.get("instruction") or status.get("instructions")
    if value:
        return str(value)
    path = Path(item) / "instruction.txt"
    return path.read_text(encoding="utf-8") if path.is_file() else Path(item).name


def _source(s, item, status, slug, instruction):
    workflow = "B" if status.get("workflow") == "B" else "A"
    if workflow == "A":
        key = str(status.get("video_id") or status.get("url") or slug)
        return s.add_source("video", video_id=str(status.get("video_id") or "") or None,
                            url=status.get("url"), language=status.get("transcript_lang"),
                            engine=status.get("engine"),
                            transcript_relpath="transcript.md"
                            if (Path(item) / "transcript.md").is_file() else None,
                            id=store.id_from_key("video:" + key))
    hashes = sorted(str(f.get("sha256") or "") for f in (status.get("input_files") or []))
    key = "|".join(h for h in hashes if h) or instruction
    return s.add_source("files", content_hash=store.id_from_key("files:" + key),
                        id=store.id_from_key("files:" + key))


def _advance(s, rid, target):
    """Walk the written transition table; never jump an illegal edge."""
    guard = 0
    while True:
        guard += 1
        if guard > 6:
            raise store.InvalidTransition(f"no path to {target}")
        current = s.get_run(rid)["state"]
        if current == target:
            return
        allowed = store.ALLOWED.get(current, set())
        if target in allowed:
            s.transition(rid, target)
            return
        if current == "queued" and target in ("ready", "failed", "cancelled"):
            s.transition(rid, "running")
        elif current == "ready" and target in ("running", "queued", "failed", "cancelled"):
            s.transition(rid, "queued")
        elif current in ("failed", "cancelled") and target not in allowed:
            s.transition(rid, "queued")
        else:
            raise store.InvalidTransition(f"{current} -> {target}")


def _snapshot_previous_outputs(s, item, run):
    """Freeze the superseded run's deliverable before the next one overwrites it.

    The snapshot is taken here, at the moment the new instruction is seen, so it
    does not depend on the pipeline's backup running afterwards.
    """
    for f in s.get_files(run["id"], "output"):
        if f["relpath"].startswith("history/"):
            continue
        live = Path(item) / f["relpath"]
        if not live.is_file():
            continue
        dest = V.backup_before_overwrite(live)
        if dest:
            s.conn.execute("UPDATE files SET relpath=? WHERE id=?",
                           (dest.relative_to(Path(item)).as_posix(), f["id"]))


def _file_entries(item, status):
    entries = []
    for position, entry in enumerate(status.get("input_files") or []):
        name = str(entry.get("name") or "")
        rel = str(entry.get("path") or f"inputs/{name}")
        path = Path(item) / rel
        nbytes = int(entry.get("bytes") or 0)
        if not nbytes and path.is_file():
            nbytes = path.stat().st_size
        entries.append({
            "role": "input", "name": name, "relpath": rel,
            "sha256": str(entry.get("sha256") or "") or None,
            "nbytes": nbytes, "position": position,
            "converted_relpath": entry.get("converted"),
            "convert_status": entry.get("convert_status") or "ok",
            "convert_error": str(entry.get("reason") or "") or None,
            "id": store.id_from_key(f"file:{Path(item).name}:{rel}"),
        })
    for sub, role in (("transcript.md", "evidence"), ("BLUEPRINT.md", "evidence")):
        path = Path(item) / sub
        if path.is_file() and not any(e["relpath"] == sub for e in entries):
            entries.append({"role": role, "name": sub, "relpath": sub,
                            "sha256": None, "nbytes": path.stat().st_size,
                            "id": store.id_from_key(f"file:{Path(item).name}:{sub}")})
    for position, name in enumerate(OUTPUT_FILES):
        path = Path(item) / name
        if path.is_file():
            entries.append({"role": "output", "name": name, "relpath": name,
                            "sha256": None, "nbytes": path.stat().st_size,
                            "position": position,
                            "id": store.id_from_key(f"file:{Path(item).name}:{name}")})
    return entries


def _preserved(s, rid):
    """Existing input/evidence rows, kept when status.json has no bundle."""
    keep = []
    for f in s.get_files(rid):
        if f["role"] not in PRESERVED_ROLES:
            continue
        keep.append({"role": f["role"], "name": f["name"],
                     "relpath": f["relpath"], "sha256": f["sha256"],
                     "nbytes": f["nbytes"], "position": f["position"],
                     "converted_relpath": f["converted_relpath"],
                     "convert_status": f["convert_status"],
                     "convert_error": f["convert_error"]})
    return keep


def sync_run(item, status):
    """Upsert one run. A changed instruction always creates a new ULID (D1)."""
    item = Path(item)
    slug = item.name
    instruction = _instruction(item, status)
    status = dict(status or {})
    status["workflow"] = "B" if status.get("workflow") == "B" else "A"
    s = _store()
    try:
        rid = current_run_id(item)
        run = s.get_run(rid)
        old_instruction = s.get_meta("instruction:" + slug)
        is_new_version = run is None or old_instruction != instruction
        if is_new_version:
            if run is not None:
                _snapshot_previous_outputs(s, item, run)
            source_id = _source(s, item, status, slug, instruction)
            rid = store.new_id()
            s.add_run(source_id=source_id, slug=slug,
                      workflow=status["workflow"], instruction=instruction,
                      output_type=str(status.get("output_type") or "prompt"),
                      state="queued", id=rid,
                      supersedes_run_id=run["id"] if run else None)
            s.set_meta("slug:" + slug, rid)
            s.set_meta("instruction:" + slug, instruction)
        target = M.legacy_state(status)
        _advance(s, rid, target)
        entries = _file_entries(item, status)
        if not any(e["role"] == "input" for e in entries):
            # A legacy Files run keeps its bundle in data/documents/, not in
            # status.json. Carry those rows onto the version being written.
            source_rid = run["id"] if (is_new_version and run) else rid
            entries = _preserved(s, source_rid) + entries
        s.replace_files(rid, entries)
        return rid
    finally:
        s.close()


def soft_delete(item):
    rid = current_run_id(item)
    s = _store()
    try:
        if s.get_run(rid):
            s.soft_delete(rid)
    finally:
        s.close()
