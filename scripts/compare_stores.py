#!/usr/bin/env python3
"""S4 step (c): compare legacy and DB-backed payloads on a COPY of the library."""
import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import migrate_to_sqlite as M  # noqa: E402
import readstore as R  # noqa: E402
import vslib as V  # noqa: E402

OUTPUT_FILES = ("GUIDE.md", "DIRECTIVE.md", "NOTE.md", "PROMPT.md")
ROUTES = ("/api/library", "/api/documents", "/api/item", "/api/output", "/api/file")


def _docs(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8")).get("documents", [])
    except (OSError, ValueError):
        return []


def _legacy_files(library, slug):
    folder = Path(library) / slug
    out = []
    for sub in ("inputs", "attachments"):
        d = folder / sub
        if d.is_dir():
            out += [{"name": p.name, "bytes": p.stat().st_size, "path": f"{sub}/{p.name}"}
                    for p in sorted(d.iterdir()) if p.is_file()]
    for name in (*OUTPUT_FILES, "transcript.md", "BLUEPRINT.md"):
        p = folder / name
        if p.is_file():
            out.append({"name": name, "bytes": p.stat().st_size, "path": name})
    state = V.load_status(folder)
    if state.get("workflow") == "B" and not state.get("input_files"):
        out += [{"name": d.get("name"), "bytes": int(d.get("bytes") or 0),
                 "path": "inputs/" + str(d.get("name"))}
                for d in _docs(Path(library).parent / "data" / "documents.json")
                if d.get("owner") == slug]
    return out


def _legacy_payloads(library, data):
    rows = V.list_items(Path(library))
    legacy_docs = _docs(Path(data) / "documents.json")
    owners = {str(r.get("slug") or "") for r in rows}
    for row in rows:
        if row.get("workflow") != "B" or row.get("input_files"):
            continue
        files = [{"name": d.get("name"), "sha256": d.get("sha256")}
                 for d in legacy_docs if d.get("owner") == row.get("slug")]
        if files:
            row["bundle"] = "documents"
            row["input_files"] = files
    items, outputs, files = {}, {}, {}
    for row in rows:
        slug = row["slug"]
        folder = Path(library) / slug
        status = V.load_status(folder)
        instruction = folder / "instruction.txt"
        items[slug] = {
            "state": V.effective_state(status), "stage": status.get("stage"),
            "workflow": status.get("workflow"), "output_type": status.get("output_type"),
            "output_file": status.get("output_file", "PROMPT.md"),
            "instruction": instruction.read_text(encoding="utf-8") if instruction.is_file() else "",
            "files": _legacy_files(library, slug),
        }
        name = status.get("output_file", "PROMPT.md")
        path = folder / name if name in OUTPUT_FILES else None
        outputs[slug] = path.read_text(encoding="utf-8")[:500000] if path and path.is_file() else None
        first = next((f for f in items[slug]["files"] if "/" in f["path"]), None)
        fp = folder / first["path"] if first else None
        files[slug] = hashlib.sha256(fp.read_bytes()).hexdigest() if fp and fp.is_file() else None
    return {
        "/api/library": rows,
        "/api/documents": [d for d in legacy_docs if not d.get("removed")
                           and (not d.get("owner") or d.get("owner") not in owners)],
        "/api/item": items,
        "/api/output": outputs,
        "/api/file": files,
    }


def _db_payloads(library, data, db):
    items, outputs, files = {}, {}, {}
    for folder in sorted(p for p in Path(library).iterdir() if p.is_dir()):
        slug = folder.name
        info = R.item_info(library, data, db, slug)
        items[slug] = {k: info[k] for k in ("state", "stage", "workflow", "output_type",
                                           "output_file", "instruction", "files")}
        name = info["output_file"]
        outputs[slug] = R.output_text(library, db, slug, name)
        first = next((f for f in info["files"] if "/" in f["path"]), None)
        files[slug] = (hashlib.sha256((folder / first["path"]).read_bytes()).hexdigest()
                       if first and (folder / first["path"]).is_file() else None)
    return {
        "/api/library": R.library_rows(library, db),
        "/api/documents": R.documents_rows(library, data, db),
        "/api/item": items,
        "/api/output": outputs,
        "/api/file": files,
    }


def _diff(route, left, right, path="", found=None):
    """Report every change to an existing (legacy) field.

    Keys the DB adds on purpose (run_id, version, version_count,
    supersedes_run_id) are additive, so only the legacy keys are compared; a
    field the legacy payload had and the DB drops is still reported.
    """
    found = found if found is not None else []
    if isinstance(left, dict) and isinstance(right, dict):
        for key in sorted(left):
            _diff(route, left.get(key), right.get(key),
                  f"{path}.{key}" if path else key, found)
    elif isinstance(left, list) and isinstance(right, list):
        if len(left) != len(right):
            found.append({"route": route, "path": path + ".length",
                          "legacy": len(left), "db": len(right)})
        for i, (a, b) in enumerate(zip(left, right)):
            _diff(route, a, b, f"{path}[{i}]", found)
    elif left != right:
        found.append({"route": route, "path": path, "legacy": left, "db": right})
    return found


def compare(library, data, db, out=None):
    legacy = _legacy_payloads(library, data)
    db_payload = _db_payloads(library, data, db)
    differences = []
    for route in ROUTES:
        differences += _diff(route, legacy[route], db_payload[route])
    report = {"routes_checked": len(ROUTES), "routes": ROUTES,
              "differences": differences, "legacy": legacy, "db": db_payload}
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8")
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--library", default=str(ROOT / "library"))
    ap.add_argument("--data", default=str(ROOT / "data"))
    ap.add_argument("--db", default=None)
    ap.add_argument("--backups", default=None)
    ap.add_argument("--out", default=str(ROOT / "data" / "evals" / "s4-store-diff.json"))
    ap.add_argument("--use-direct", action="store_true",
                    help="read the given paths directly instead of copying them")
    args = ap.parse_args(argv)
    tmp = None
    library, data = Path(args.library), Path(args.data)
    if not args.use_direct:
        tmp = tempfile.TemporaryDirectory()
        library = Path(tmp.name) / "library"
        data = Path(tmp.name) / "data"
        shutil.copytree(args.library, library)
        shutil.copytree(args.data, data)
    db = Path(args.db) if args.db else data / "store.sqlite3"
    needs_migration = True
    if db.exists():
        try:
            import store  # noqa: E402
            s = store.Store(db)
            try:
                needs_migration = not s.list_runs(include_deleted=True)
            finally:
                s.close()
        except Exception:  # noqa: BLE001 - corrupt/old db: migrate fresh
            needs_migration = True
    if needs_migration:
        M.migrate(library, data, db, backups=args.backups or (data.parent / "backups"),
                  apply=True)
    report = compare(library, data, db, out=args.out)
    print(json.dumps({"routes_checked": report["routes_checked"],
                      "differences": len(report["differences"]),
                      "detail": report["differences"][:25], "report": args.out},
                     indent=2, ensure_ascii=False))
    if tmp:
        tmp.cleanup()
    return 0


if __name__ == "__main__":
    sys.exit(main())
