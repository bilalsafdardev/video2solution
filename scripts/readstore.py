#!/usr/bin/env python3
"""S4 step (c): DB-backed reads for the affected API payloads.

Display-only fields still come from the on-disk status.json during the
transition; identity, state and file rows come from SQLite. Step (e) removes
the legacy registries, not the per-run status file.
"""
import json
import os
from pathlib import Path

import store
import vslib as V

OUTPUT_FILES = ("GUIDE.md", "DIRECTIVE.md", "NOTE.md", "PROMPT.md")
ITEM_SUBDIRS = ("inputs", "attachments")


def enabled():
    return os.environ.get("V2S_STORE", "").strip().lower() == "sqlite"


def db_path():
    return store.DB_PATH


def slug_to_id(slug, db=None):
    s = store.Store(db or db_path())
    try:
        return s.get_meta("slug:" + str(slug)) or store.id_from_key("run:" + str(slug))
    finally:
        s.close()


def _app_path(library, slug, rel):
    """Resolve a stored relpath: item files are item-relative, legacy document
    and history files are app-root-relative ("data/...", "history/...").

    Relative paths are never allowed to escape the item folder or APP_ROOT.
    """
    rel = str(rel or "")
    if not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
        return None
    if rel.split("/")[0] in ("data", "backups"):
        root = Path(library).resolve().parent
        path = (root / rel).resolve()
        try:
            path.relative_to(root)
        except ValueError:
            return None
        return path
    root = (Path(library) / str(slug)).resolve()
    path = (root / rel).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return None
    return path


def _display_path(f):
    """Legacy bundle documents lived in data/documents but were listed as
    inputs/<name>. Keep that display path so old links and tests stay valid."""
    rel = str(f["relpath"])
    if rel.startswith("data/"):
        return "inputs/" + str(f["name"])
    return rel


def _file_sort(f):
    rel = str(f["relpath"])
    name = str(f["name"])
    if rel.startswith("data/"):
        # Legacy documents keep documents.json registration order.
        return (4, 0, int(f.get("position") or 0), name)
    if "/" in rel:
        sub = rel.split("/", 1)[0]
        return (0, ITEM_SUBDIRS.index(sub) if sub in ITEM_SUBDIRS else 9, 0, rel)
    if rel in OUTPUT_FILES:
        return (1, OUTPUT_FILES.index(rel), 0, "")
    if rel == "transcript.md":
        return (2, 0, 0, "")
    if rel == "BLUEPRINT.md":
        return (3, 0, 0, "")
    return (4, 1, 0, rel)


def library_rows(library, db=None):
    """Rows for /api/library, with identity and files sourced from SQLite."""
    s = store.Store(db or db_path())
    rows = V.list_items(Path(library))
    try:
        for row in rows:
            rid = slug_to_id(row.get("slug"), db)
            run = s.get_run(rid)
            if not run:
                continue
            version_rows = s.conn.execute(
                "SELECT id FROM runs WHERE slug=? ORDER BY created, id",
                (str(row.get("slug")),)).fetchall()
            row["run_id"] = rid
            row["version"] = next((i for i, v in enumerate(version_rows, 1)
                                   if v["id"] == rid), 1)
            row["version_count"] = len(version_rows)
            row["supersedes_run_id"] = run["supersedes_run_id"]
            row["state"] = run["state"]
            if run["stage"]:
                row["stage"] = run["stage"]
            row["workflow"] = run["workflow"]
            if run["output_type"]:
                row["output_type"] = run["output_type"]
            files = s.get_files(rid)
            row["input_files"] = [{"name": f["name"], "sha256": f["sha256"]}
                                  for f in files if f["role"] == "input"]
            if any(f["relpath"].startswith("data/") for f in files if f["role"] == "input"):
                row["bundle"] = "documents"
            source = s.conn.execute(
                "SELECT * FROM sources WHERE id=?", (run["source_id"],)).fetchone()
            if source:
                row["url"] = source["url"]
                row["video_id"] = source["video_id"]
                row["engine"] = source["engine"]
                row["transcript_lang"] = source["language"]
    finally:
        s.close()
    return rows


def documents_rows(library, data, db=None):
    """Rows for /api/documents: unowned legacy docs, with owners from the DB."""
    s = store.Store(db or db_path())
    try:
        owners = set()
        for path in Path(library).iterdir():
            if path.is_dir() and s.get_run(slug_to_id(path.name, db)):
                owners.add(path.name)
    finally:
        s.close()
    path = Path(data) / "documents.json"
    try:
        docs = json.loads(path.read_text(encoding="utf-8")).get("documents", [])
    except (OSError, ValueError):
        docs = []
    return [d for d in docs if not d.get("removed")
            and (not d.get("owner") or d.get("owner") not in owners)]


def input_hashes(slug, db=None):
    """Input file hashes for one run, used by duplicate detection (S4e)."""
    rid = slug_to_id(slug, db)
    s = store.Store(db or db_path())
    try:
        rows = s.get_files(rid, "input")
    finally:
        s.close()
    return [{"name": f["name"], "sha256": f["sha256"]} for f in rows if f["sha256"]]


def item_info(library, data, db, slug):
    """Payload for /api/item: DB state + file rows, disk for instruction text."""
    folder = Path(library) / str(slug)
    status = V.load_status(folder)
    s = store.Store(db or db_path())
    try:
        rid = slug_to_id(slug, db)
        run = s.get_run(rid)
        files = ([{"name": f["name"], "bytes": f["nbytes"], "path": _display_path(f)}
                  for f in sorted(s.get_files(rid), key=_file_sort)] if run else [])
        versions = _versions(s, slug)
    finally:
        s.close()
    instruction_path = folder / "instruction.txt"
    return {
        "ok": True, "slug": slug, "files": files,
        "instruction": instruction_path.read_text(encoding="utf-8")
        if instruction_path.is_file() else "",
        "state": run["state"] if run else status.get("state"),
        "stage": run["stage"] if run else status.get("stage"),
        "workflow": run["workflow"] if run else status.get("workflow"),
        "url": status.get("url"),
        "prompt": status.get("prompt"),
        "error": run["error"] if run else status.get("error"),
        "warnings": status.get("warnings") or [],
        "output_type": run["output_type"] if run else status.get("output_type", "prompt"),
        "output_file": status.get("output_file", "PROMPT.md"),
        "duplicate": status.get("duplicate"),
        "retryable": bool(run["retryable"]) if run else status.get("retryable", False),
        "run_id": rid if run else None,
        "versions": versions,
    }


def _versions(s, slug):
    """Every run ever recorded for this folder, oldest first (D1)."""
    rows = s.conn.execute(
        "SELECT id, state, output_type, created, supersedes_run_id FROM runs "
        "WHERE slug=? ORDER BY created, id", (str(slug),)).fetchall()
    out = []
    for index, row in enumerate(rows, start=1):
        run_files = s.get_files(row["id"], "output")
        out.append({
            "run_id": row["id"], "version": index, "state": row["state"],
            "output_type": row["output_type"], "created": row["created"],
            "supersedes_run_id": row["supersedes_run_id"],
            "output_file": run_files[0]["name"] if run_files else None,
            "output_path": _display_path(run_files[0]) if run_files else None,
        })
    return out


def _resolve(library, db, slug, rel, allowed, rid=None):
    rid = rid or slug_to_id(slug, db)
    s = store.Store(db or db_path())
    try:
        row = s.conn.execute(
            "SELECT relpath FROM files WHERE run_id=? AND relpath=?",
            (rid, rel)).fetchone()
        if not row and rel.startswith("inputs/"):
            # Legacy bundle documents are listed as inputs/<name> but stored
            # under data/documents/. Match by the visible file name.
            row = s.conn.execute(
                "SELECT relpath FROM files WHERE run_id=? AND role='input' AND name=?",
                (rid, rel.split("/", 1)[1])).fetchone()
    finally:
        s.close()
    if row:
        return _app_path(library, slug, row["relpath"])
    if rel in allowed:
        return _app_path(library, slug, rel)
    return None


def output_text(library, db, slug, name, rid=None):
    path = _resolve(library, db, slug, name,
                    (*OUTPUT_FILES, "transcript.md", "BLUEPRINT.md"), rid=rid)
    return path.read_text(encoding="utf-8", errors="replace")[:500000] if path and path.is_file() else None


def version_output_text(library, db, slug, rid):
    """Deliverable text for one specific run version (D1 version history)."""
    s = store.Store(db or db_path())
    try:
        run = s.get_run(rid)
        if not run or str(run.get("slug") or "") != str(slug):
            return None
        rows = s.get_files(rid, "output")
    finally:
        s.close()
    if not rows:
        return None
    entry = sorted(rows, key=_file_sort)[0]
    return output_text(library, db, slug, entry["name"], rid=rid)


def file_path(library, db, slug, rel):
    allowed = set((*OUTPUT_FILES, "transcript.md", "BLUEPRINT.md"))
    if "/" in rel and rel.split("/")[0] in ("inputs", "attachments", "history", "versions"):
        allowed.add(rel)
    return _resolve(library, db, slug, rel, allowed)
