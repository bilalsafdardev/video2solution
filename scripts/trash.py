#!/usr/bin/env python3
"""Trash purge — remove only big/media files old enough, only inside trash/.

Scope is deliberately narrow (§2 non-destructive by default):
  * paths must resolve under <app>/trash/ — never library/, data/, .env, or the root
  * regular files only; symlinks are never followed or deleted
  * the clock is time-in-trash, not the source file's mtime: the age of a trashed
    item folder is stamped when it is moved (server.py os.utime on the destination)
  * eligible = age >= V2S_TRASH_PURGE_HOURS AND (size >= V2S_TRASH_PURGE_MIN_BYTES
              OR a media extension)
  * small text/metadata files (.md, .json) are never eligible for the automatic
    sweep, so an item's recoverable core survives
  * the sweep and manual selection are separate: purge_paths() can target ANY
    regular file in trash, but only through the confirming UI
  * every action is appended to data/trash_purge.jsonl

The default 50 MiB upload cap means big files should already be rejected before
they reach disk; this sweep is a defensive net for files that end up in trash.
"""
import json
import os
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path

import vslib as V

MEDIA_EXT = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".mpg", ".mpeg",
             ".flv", ".wmv", ".m4a", ".mp3", ".wav", ".ogg", ".opus", ".flac", ".aac"}


def _env_int(name, default):
    try:
        return int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        return default


def _env_bool(name, default):
    truthy = ("1", "true", "on", "yes")
    return str(os.environ.get(name, "true" if default else "false")).strip().lower() in truthy


def settings():
    return {
        "enabled": _env_bool("V2S_TRASH_PURGE_ENABLED", True),
        "max_age_hours": _env_int("V2S_TRASH_PURGE_HOURS", 24),
        "min_bytes": _env_int("V2S_TRASH_PURGE_MIN_BYTES", 50 * 1024 * 1024),
        "interval_min": _env_int("V2S_TRASH_PURGE_INTERVAL_MIN", 15),
        "dry_run": _env_bool("V2S_TRASH_PURGE_DRY_RUN", False),
    }


def trash_dir():
    """Trash root, resolved at call time (tests may monkeypatch vslib.APP_ROOT)."""
    return V.APP_ROOT / "trash"


def audit_path():
    return V.APP_ROOT / "data" / "trash_purge.jsonl"


def log_action(entry):
    path = audit_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _walk(root):
    """Yield regular-file paths under root. Never follows symlinks."""
    root = Path(root).resolve()
    if not root.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in dirnames if not (Path(dirpath) / d).is_symlink()]
        for name in filenames:
            p = Path(dirpath) / name
            try:
                if p.is_symlink() or not p.is_file():
                    continue
                real = p.resolve()
                if real != root and root not in real.parents:
                    continue
            except OSError:
                continue
            yield p


def _contains_symlink(root):
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        if any((Path(dirpath) / name).is_symlink() for name in (*dirnames, *filenames)):
            return True
    return False


def _top_entries(root):
    """Top-level entries of the trash root; symlinks skipped."""
    root = Path(root).resolve()
    if not root.is_dir():
        return
    for child in sorted(root.iterdir()):
        try:
            if child.is_symlink():
                continue
            st = child.stat()
        except OSError:
            continue
        yield child, st


def candidates(trash_root=None, now=None, cfg=None):
    """List eligible files without deleting anything.

    Age is measured from when the entry entered trash: a trashed item folder's
    mtime is stamped on move, and a loose file's own mtime is used.
    """
    cfg = cfg or settings()
    now = time.time() if now is None else now
    root = Path(trash_root or trash_dir()).resolve()
    out = []
    for child, st in _top_entries(root):
        age_h = (now - st.st_mtime) / 3600.0
        if age_h < cfg["max_age_hours"]:
            continue
        if child.is_dir():
            files = list(_walk(child))
        elif child.is_file():
            files = [child]
        else:
            continue
        for p in files:
            try:
                sz = p.stat().st_size
            except OSError:
                continue
            big = sz >= cfg["min_bytes"]
            media = p.suffix.lower() in MEDIA_EXT
            if not (big or media):
                continue
            out.append({"path": str(p), "bytes": sz, "age_hours": round(age_h, 2),
                        "reason": "size" if big else "media"})
    out.sort(key=lambda r: r["path"])
    return out


def sweep(trash_root=None, dry_run=False, now=None, cfg=None):
    """Delete eligible files (or only report them when dry_run)."""
    cfg = cfg or settings()
    now = time.time() if now is None else now
    acted = []
    for row in candidates(trash_root, now=now, cfg=cfg):
        entry = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "action": "dry-run" if dry_run else "purge",
                 "path": row["path"], "bytes": row["bytes"],
                 "age_hours": row["age_hours"], "reason": row["reason"]}
        if not dry_run:
            try:
                Path(row["path"]).unlink()
            except OSError as exc:
                entry["error"] = str(exc)
        log_action(entry)
        acted.append(entry)
    return acted


def all_files(trash_root=None, now=None, cfg=None):
    """Every regular file under trash/, with its 24 h eligibility flag.

    Deletes nothing. Powers the drawer's manual selection.
    """
    cfg = cfg or settings()
    now = time.time() if now is None else now
    root = Path(trash_root or trash_dir()).resolve()
    eligible = {r["path"] for r in candidates(trash_root, now=now, cfg=cfg)}
    out = []
    for child, st in _top_entries(root):
        age_h = (now - st.st_mtime) / 3600.0
        files = list(_walk(child)) if child.is_dir() else [child]
        for p in files:
            try:
                sz = p.stat().st_size
            except OSError:
                continue
            key = str(p)
            out.append({"path": key, "bytes": sz, "age_hours": round(age_h, 2),
                        "eligible": key in eligible})
    out.sort(key=lambda r: r["path"])
    return out


def purge_paths(paths, dry_run=False, trash_root=None):
    """Delete exactly the named files or item directories, and only within trash.

    Symlinks and anything resolving outside the trash root are refused and
    reported in the returned entry rather than followed or deleted.
    """
    root = Path(trash_root or trash_dir()).resolve()
    acted = []
    for raw in paths or []:
        entry = {"ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "action": "dry-run" if dry_run else "purge",
                 "path": str(raw), "bytes": None, "age_hours": None,
                 "reason": "selected"}
        try:
            p = Path(str(raw))
            if not p.is_absolute():
                p = V.APP_ROOT / p
            if p.is_symlink():
                raise ValueError("symlink refused")
            for ancestor in p.parents:
                if ancestor == root:
                    break
                if ancestor.is_symlink():
                    raise ValueError("symlink path refused")
            real = p.resolve()
            if real == root or root not in real.parents:
                raise ValueError("outside trash")
            mtime = real.stat().st_mtime
            if real.is_dir():
                if _contains_symlink(real):
                    raise ValueError("directory contains symlink")
                files = list(_walk(real))
                entry["bytes"] = sum(f.stat().st_size for f in files)
                if not dry_run:
                    shutil.rmtree(real)
            elif real.is_file():
                entry["bytes"] = real.stat().st_size
                if not dry_run:
                    real.unlink()
            else:
                raise ValueError("not a regular file or directory")
            entry["path"] = str(real)
            entry["age_hours"] = round((time.time() - mtime) / 3600.0, 2)
        except (OSError, ValueError) as exc:
            entry["error"] = str(exc)
        log_action(entry)
        acted.append(entry)
    return acted


def listing(trash_root=None):
    root = Path(trash_root or trash_dir()).resolve()
    items, total = [], 0
    if root.is_dir():
        for child, st in _top_entries(root):
            size, files = 0, 0
            if child.is_dir():
                for p in _walk(child):
                    try:
                        size += p.stat().st_size
                        files += 1
                    except OSError:
                        pass
            elif child.is_file():
                try:
                    size = st.st_size
                    files = 1
                except OSError:
                    pass
            items.append({"name": child.name, "path": str(child), "is_dir": child.is_dir(),
                          "bytes": size, "files": files, "mtime": st.st_mtime})
            total += size
    return {"root": str(root), "items": items, "total_bytes": total}
