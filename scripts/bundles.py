#!/usr/bin/env python3
"""Workflow B input bundles.

One workflow run owns one input bundle. Uploaded files are copied into the
run folder; they are not registered as separate documents in the shared
document library. Duplicate detection reads the hashes stored on the bundle.
"""
import hashlib
import os
import re
import shutil
from pathlib import Path

import documents as D      # noqa: E402  # conversion only, never registration
import readstore as RS     # noqa: E402  # store-mode hash lookup
import vslib as V          # noqa: E402

INPUT_DIR = "inputs"
CONVERT_DIR = ".converted"


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def title_for(instruction):
    """A short context title for one run, taken from the instruction."""
    text = " ".join(str(instruction or "").split())
    text = re.sub(
        r"^(?:please\s+)?(?:write|create|make|build|prepare|draft|generate|produce|"
        r"give|explain|summarize|list|read)\s+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^(?:a|an|the|me)\s+", "", text, flags=re.IGNORECASE)
    text = re.sub(
        r"^(?:guide|instructions?|steps?|summary|note|document|plan|prompt)\s+"
        r"(?:to|for|on|about|of)\s+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^(?:a|an|the|me)\s+", "", text, flags=re.IGNORECASE)
    text = re.split(r"(?<=[.!?])\s+", text)[0]
    text = text.strip(" \t-:–—,.;|")[:72].strip()
    if not text:
        return "Files only run"
    return text[0].upper() + text[1:]


def store(item, files):
    """Copy uploads into one run input bundle and convert them in place."""
    item = Path(item)
    inputs = item / INPUT_DIR
    converted_dir = inputs / CONVERT_DIR
    inputs.mkdir(parents=True, exist_ok=True)
    converted_dir.mkdir(parents=True, exist_ok=True)

    entries = []
    for source in files:
        source = Path(source)
        if not source.is_file():
            continue
        digest = sha256(source)
        name = source.name
        dest = inputs / name
        if dest.exists() and sha256(dest) != digest:
            dest = inputs / f"{digest[:12]}-{name}"
        if not dest.exists():
            shutil.copy2(source, dest)
        converted = converted_dir / f"{digest[:12]}.md"
        convert_status, reason = "ok", ""
        if not converted.is_file():
            if not shutil.which("markitdown"):
                convert_status, reason = "missing_tool", "markitdown is not installed"
            else:
                try:
                    result = D.to_markdown(dest, converted)
                    if not result or not converted.is_file() or converted.stat().st_size == 0:
                        convert_status, reason = "empty", "no usable text extracted"
                except Exception as exc:
                    convert_status, reason = "error", str(exc)[:200]
        entries.append({
            "id": digest[:12], "name": dest.name, "type": D.classify(dest.name),
            "bytes": dest.stat().st_size, "sha256": digest,
            "path": f"{INPUT_DIR}/{dest.name}",
            "converted": str(converted.relative_to(item)) if convert_status == "ok" else None,
            "convert_status": convert_status, "reason": reason,
        })
    return entries


def find_duplicate(library, hashes):
    """Return the run bundle that already owns any uploaded hash.

    In store mode the legacy document registry is retired, so the hashes come
    from the DB file rows; in legacy mode they come from documents.json.
    """
    wanted = {str(h) for h in (hashes or []) if str(h)}
    if not wanted:
        return None
    store_mode = RS.enabled()
    for row in V.list_items(Path(library)):
        path = Path(row.get("path") or "")
        if not path.is_dir():
            continue
        state = V.load_status(path)
        files = state.get("input_files") or []
        if not files and state.get("workflow") == "B" and not store_mode:
            files = [{"name": d.get("name"), "sha256": d.get("sha256")}
                     for d in D.list_documents()
                     if d.get("owner") == row.get("slug")]
        if not files and store_mode:
            files = RS.input_hashes(row.get("slug"))
        hits = [f for f in files if str(f.get("sha256") or "") in wanted]
        if hits:
            return {"slug": row.get("slug"), "title": row.get("title"),
                    "workflow": state.get("workflow"), "files": hits}
    return None


def output_names(item):
    """Generated files for one run, listed as a collective output."""
    item = Path(item)
    state = V.load_status(item)
    names = []
    for name in state.get("outputs") or []:
        if (item / name).is_file() and name not in names:
            names.append(name)
    fallback = state.get("output_file")
    if fallback and (item / fallback).is_file() and fallback not in names:
        names.append(fallback)
    return names
