#!/usr/bin/env python3
"""Document library + duplicate detection. Local only; no external service.

Uses the locally installed `markitdown` CLI for conversion. Files are copied
into data/documents/ (never deleted); removal only marks the registry entry.
"""
import hashlib
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import vslib as V

APP_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = APP_ROOT / "data" / "documents"
REGISTRY = APP_ROOT / "data" / "documents.json"

TYPE_MAP = {
    ".pdf": "PDF", ".doc": "Word", ".docx": "Word", ".odt": "Word",
    ".xls": "Spreadsheet", ".xlsx": "Spreadsheet", ".ods": "Spreadsheet", ".csv": "Spreadsheet",
    ".ppt": "Slides", ".pptx": "Slides", ".odp": "Slides",
    ".png": "Image", ".jpg": "Image", ".jpeg": "Image", ".gif": "Image", ".webp": "Image",
    ".mp3": "Audio", ".wav": "Audio", ".m4a": "Audio", ".ogg": "Audio",
    ".txt": "Text", ".md": "Text", ".json": "Text", ".html": "Text",
}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def classify(name):
    return TYPE_MAP.get(Path(name).suffix.lower(), "Other")


def load_registry():
    if REGISTRY.is_file():
        try:
            return json.loads(REGISTRY.read_text(encoding="utf-8"))
        except ValueError:
            pass
    return {"documents": []}


def save_registry(data):
    V.atomic_json_write(REGISTRY, data)


def list_documents(include_removed=False):
    rows = load_registry().get("documents", [])
    return [r for r in rows if include_removed or not r.get("removed")]


def find_by_hash(digest):
    for r in load_registry().get("documents", []):
        if r.get("sha256") == digest and not r.get("removed"):
            return r
    return None


def to_markdown(path, out):
    path, out = Path(path), Path(out)
    if _run_converter("markitdown", [str(path), "-o", str(out)], out):
        return out
    # markitdown may ship without its [pdf] extra. pdftotext is part of the
    # system poppler already used for reading PDFs, so use it as a local
    # fallback instead of failing the whole run.
    if path.suffix.lower() == ".pdf":
        if _run_converter("pdftotext", ["-layout", str(path), str(out)], out):
            return out
    return None


def _run_converter(name, argv, out):
    exe = shutil.which(name)
    if not exe:
        return False
    try:
        p = subprocess.run([exe, *argv], capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return p.returncode == 0 and out.is_file() and out.stat().st_size > 0


def register(path, owner=None, force=False, topic=None):
    """Copy, classify, hash, convert. Returns (entry, duplicate_flag)."""
    path = Path(path)
    digest = sha256(path)
    existing = find_by_hash(digest)
    if existing and not force:
        if topic and not existing.get("topic"):
            existing["topic"] = topic
            save_registry(load_registry())
        return existing, True
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    dest = DOCS_DIR / (digest[:12] + path.suffix.lower())
    if not dest.exists():
        shutil.copy2(path, dest)
    converted = to_markdown(dest, DOCS_DIR / (digest[:12] + ".md"))
    entry = {
        "id": digest[:12], "name": path.name, "type": classify(path.name),
        "bytes": path.stat().st_size, "sha256": digest,
        "path": str(dest.relative_to(APP_ROOT)),
        "converted": str(converted.relative_to(APP_ROOT)) if converted else None,
        "owner": owner, "created": now(), "removed": False,
        "topic": str(topic or "").strip()[:120],
    }
    data = load_registry()
    data["documents"] = [r for r in data.get("documents", []) if r.get("id") != entry["id"]]
    data["documents"].append(entry)
    save_registry(data)
    return entry, bool(existing)


def rename(doc_id, name):
    name = str(name or "").strip()
    if not name:
        return None
    data = load_registry()
    for row in data.get("documents", []):
        if row.get("id") == doc_id:
            row["name"] = name[:200]
            save_registry(data)
            return row
    return None


def mark_removed(doc_id):
    data = load_registry()
    for r in data.get("documents", []):
        if r.get("id") == doc_id:
            r["removed"] = True
            r["removed_at"] = now()
    save_registry(data)
    return {"ok": True, "id": doc_id}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--owner")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    entry, dup = register(a.file, a.owner, a.force)
    print(json.dumps({"ok": True, "entry": entry, "duplicate": dup}))
