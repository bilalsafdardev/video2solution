#!/usr/bin/env python3
"""S4 step (b): fold legacy JSON metadata into SQLite. Dry-run by default.

Deletes nothing. With --apply it writes a timestamped backup of library/ and
data/ before touching the DB. All ids are derived from legacy keys, so a second
run is a no-op.
"""
import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import store  # noqa: E402

APP_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_FILES = ("GUIDE.md", "DIRECTIVE.md", "NOTE.md", "PROMPT.md")
STATE_MAP = {
    "queued": "queued", "running": "running", "ingesting": "running",
    "transcribing": "running", "documents": "running", "prompting": "running",
    "understanding": "ready", "blueprint-ready": "ready", "building": "ready",
    "verifying": "ready", "ready": "ready", "done": "ready",
    "failed": "failed", "error": "failed", "cancelled": "cancelled",
    "canceled": "cancelled", "stopping": "cancelled", "removed": "cancelled",
    "archived": "ready",
}


def _json(path, fallback):
    if not path.is_file():
        return fallback
    try:
        return json.loads(path.read_text(encoding="utf-8")) or fallback
    except ValueError:
        return fallback


def _stamp_text(value):
    return str(value or datetime.now(timezone.utc).isoformat(timespec="seconds"))


def _digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def legacy_state(status):
    return STATE_MAP.get(str(status.get("state") or "").lower(), "running")


def _source_id(status, slug):
    if status.get("workflow") == "B":
        key = "files:" + str(status.get("instruction") or status.get("instructions") or slug)
    else:
        key = "video:" + str(status.get("video_id") or status.get("url") or slug)
    return store.id_from_key(key)


def _plan_rows(library, documents):
    """Read-only: build the rows we would insert."""
    rows = []
    for folder in sorted(p for p in library.iterdir() if p.is_dir()):
        status_path = folder / "status.json"
        if not status_path.is_file():
            continue
        try:
            st = json.loads(status_path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        slug = folder.name
        workflow = "B" if st.get("workflow") == "B" else "A"
        source_key = ("files:" + str(st.get("instruction") or st.get("instructions") or slug)
                      if workflow == "B"
                      else "video:" + str(st.get("video_id") or st.get("url") or slug))
        instruction_path = folder / "instruction.txt"
        instruction = (instruction_path.read_text(encoding="utf-8")
                       if instruction_path.is_file()
                       else str(st.get("instructions") or st.get("instruction") or slug))
        rows.append({
            "slug": slug, "folder": folder, "status": st,
            "source_id": _source_id(st, slug),
            "source_kind": "files" if workflow == "B" else "video",
            "video_id": str(st.get("video_id") or "") or None,
            "url": st.get("url"),
            "content_hash": (store.id_from_key(source_key) if workflow == "B" else None),
            "language": st.get("transcript_lang"), "engine": st.get("engine"),
            "transcript_relpath": "transcript.md" if (folder / "transcript.md").is_file() else None,
            "run_id": store.id_from_key("run:" + slug),
            "workflow": workflow, "instruction": instruction,
            "output_type": str(st.get("output_type") or "prompt"),
            "state": legacy_state(st), "stage": str(st.get("stage") or ""),
            "error": st.get("error"), "retryable": 1 if st.get("retryable") else 0,
            "removed": st.get("removed"), "updated": _stamp_text(st.get("updated")),
            "documents": [d for d in documents if d.get("owner") == slug],
        })
    return rows


def _write_rows(s, rows, groups, data):
    seen_files = set()
    for row in rows:
        folder, st, rid = row["folder"], row["status"], row["run_id"]
        s.add_source(
            row["source_kind"], video_id=row["video_id"], url=row["url"],
            content_hash=row["content_hash"], language=row["language"],
            engine=row["engine"], transcript_relpath=row["transcript_relpath"],
            id=row["source_id"])
        s.add_run(source_id=row["source_id"], workflow=row["workflow"],
                  instruction=row["instruction"], output_type=row["output_type"],
                  state=row["state"], stage=row["stage"], id=rid,
                  slug=row["slug"])
        s.set_meta("slug:" + row["slug"], rid)
        s.set_meta("instruction:" + row["slug"], row["instruction"])
        if row["state"] in ("failed", "cancelled"):
            s.conn.execute(
                "UPDATE runs SET error=?, retryable=?, deleted_at=? WHERE id=?",
                (row["error"], row["retryable"],
                 row["updated"] if row["removed"] else None, rid))
        by_name = {str(f.get("name")): f for f in (st.get("input_files") or [])}
        for sub_index, sub in enumerate(("inputs", "attachments")):
            folder_files = folder / sub
            if not folder_files.is_dir():
                continue
            for position, path in enumerate(sorted(folder_files.iterdir())):
                if not path.is_file():
                    continue
                rel = f"{sub}/{path.name}"
                if rel in seen_files:
                    continue
                seen_files.add(rel)
                meta = by_name.get(path.name, {})
                s.add_file(
                    rid, "input", path.name, rel, _digest(path), path.stat().st_size,
                    position=sub_index * 1000 + position,
                    converted_relpath=meta.get("converted"),
                    convert_status=meta.get("convert_status") or "ok",
                    convert_error=str(meta.get("reason") or "") or None,
                    id=store.id_from_key(f"file:{row['slug']}:{rel}"))
        for position, doc in enumerate(row["documents"]):
            # documents.json paths are app-root-relative. Older files wrote
            # "documents/<id>.md", current ones "data/documents/<id>.md";
            # normalize to the data/ form exactly once.
            raw = str(doc.get("path") or "").strip() or f"documents/{doc.get('id')}.md"
            rel = raw if raw.startswith(("data/", "history/")) else "data/" + raw
            if rel in seen_files:
                continue
            seen_files.add(rel)
            path = APP_ROOT / rel
            s.add_file(rid, "input", str(doc.get("name") or path.name), rel,
                       doc.get("sha256") or None, int(doc.get("bytes") or 0),
                       position=position,
                       id=store.id_from_key(f"file:{row['slug']}:{rel}"))
        for name, role in (("transcript.md", "evidence"), ("BLUEPRINT.md", "evidence")):
            path = folder / name
            if path.is_file():
                s.add_file(rid, role, name, name, _digest(path), path.stat().st_size,
                           id=store.id_from_key(f"file:{row['slug']}:{name}"))
        for position, name in enumerate(OUTPUT_FILES):
            path = folder / name
            if path.is_file():
                s.add_file(rid, "output", name, name, _digest(path), path.stat().st_size,
                           position=position,
                           id=store.id_from_key(f"file:{row['slug']}:{name}"))
    for group in groups:
        gid = str(group.get("id") or "")
        if not gid:
            continue
        s.add_group(gid, str(group.get("name") or gid), group.get("kind"),
                    None, 1 if group.get("removed") else 0)
    for row in rows:
        label = row["status"].get("group")
        if not label:
            continue
        for group in groups:
            if str(group.get("name")) == str(label):
                s.add_group_member(str(group.get("id")), row["run_id"], str(label))


def migrate(library, data, db, backups=None, apply=False):
    library, data, db = Path(library), Path(data), Path(db)
    documents = _json(data / "documents.json", {}).get("documents", [])
    groups = _json(data / "groups.json", {}).get("groups", [])
    rows = _plan_rows(library, documents)
    backup = None
    if apply:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-%f")
        backup = Path(backups or (APP_ROOT / "backups")) / stamp
        backup.mkdir(parents=True, exist_ok=False)
        shutil.copytree(library, backup / "library", dirs_exist_ok=True)
        shutil.copytree(data, backup / "data", dirs_exist_ok=True)
        s = store.Store(db)
    else:
        s = store.Store(":memory:")
    try:
        s.initialize()
        _write_rows(s, rows, groups, data)
        counts = {
            "runs": len(s.list_runs(include_deleted=True)),
            "sources": s.conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0],
            "files": s.conn.execute("SELECT COUNT(*) FROM files").fetchone()[0],
            "groups": s.conn.execute("SELECT COUNT(*) FROM groups").fetchone()[0],
        }
    finally:
        s.close()
    return {"applied": bool(apply), "backup": str(backup) if backup else None, **counts}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--library", default=str(APP_ROOT / "library"))
    ap.add_argument("--data", default=str(APP_ROOT / "data"))
    ap.add_argument("--db", default=str(store.DB_PATH))
    ap.add_argument("--backups", default=None)
    ap.add_argument("--apply", action="store_true", help="write after backing up")
    args = ap.parse_args(argv)
    print(json.dumps(migrate(args.library, args.data, args.db, args.backups,
                             apply=args.apply), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
