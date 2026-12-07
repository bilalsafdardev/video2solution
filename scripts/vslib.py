#!/usr/bin/env python3
"""video2solution — shared library/status helpers. Stdlib only.

Single source of truth per item = status.json. Atomic writes everywhere.
Library root: $VS_LIBRARY or ~/Projects/video2solution/library.
"""
import fcntl
import json
import os
import re
import shutil
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

APP_ROOT = Path(__file__).resolve().parent.parent
RECORDS = APP_ROOT / "data" / "records.json"
_RECORD_THREAD_LOCK = threading.Lock()
_STATUS_THREAD_LOCK = threading.Lock()
YOUTUBE_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com",
                           "music.youtube.com", "youtu.be"})


def valid_youtube_url(value):
    """Only http(s) YouTube URLs, never an option or a lookalike host."""
    text = str(value or "").strip()
    if not text or text.startswith("-"):
        return False
    try:
        parsed = urlparse(text)
    except ValueError:
        return False
    return (parsed.scheme.lower() in ("http", "https")
            and bool(parsed.hostname)
            and parsed.hostname.lower() in YOUTUBE_HOSTS
            and not parsed.username and not parsed.password)

DEFAULT_LIBRARY = Path(os.environ.get("VS_LIBRARY", str(APP_ROOT / "library")))
RESERVED_DIRS = {"documents", "trash", "data", "extractions"}


def load_env(path=None):
    """Load the app's own .env into os.environ (defaults only; never overrides).

    Stdlib only. Keys are read at runtime and never printed or logged.
    """
    path = Path(path or (APP_ROOT / ".env"))
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
    return True


load_env()

# Stage machine for Workflow A (full) and B (direct).
STAGES = ["queued", "transcribing", "documents", "prompting", "ready",
          "failed", "cancelled", "removed"]
STAGE_LABELS = {
    "queued": "Queued", "transcribing": "Transcribing", "documents": "Documents",
    "prompting": "Building prompt", "ready": "Ready", "failed": "Failed",
    "cancelled": "Stopped", "removed": "Removed",
}

# Canonical run state, written as `state` (the approved S4 enum).
STATES = ["queued", "running", "ready", "failed", "cancelled"]
DONE_STATES = {"ready"}

# Values from older status.json files. Read-only: every write is canonical.
LEGACY_STATE_ALIASES = {
    "ingesting": "running",
    "understanding": "running",
    "blueprint-ready": "ready",
    "stopping": "cancelled",
    "removed": "cancelled",
}
_STAGE_FOR_STATE = {
    "queued": "queued", "ingesting": "transcribing", "understanding": "documents",
    "blueprint-ready": "ready", "failed": "failed", "cancelled": "cancelled",
    "removed": "removed", "running": "prompting", "ready": "ready",
}
_STATE_FOR_STAGE = {
    "queued": "queued", "transcribing": "running", "documents": "running",
    "prompting": "running", "ready": "ready", "failed": "failed",
    "cancelled": "cancelled", "removed": "cancelled",
}


def canonical_state(value, default="queued"):
    text = str(value or "").strip()
    if text in STATES:
        return text
    return LEGACY_STATE_ALIASES.get(text, default)


def effective_state(status):
    """Canonical state for a status dict, including old files, without rewriting."""
    st = status or {}
    state = st.get("state")
    if state and (state in STATES or state in LEGACY_STATE_ALIASES):
        return canonical_state(state)
    return _STATE_FOR_STAGE.get(st.get("stage"), "queued")


def is_done(status):
    return effective_state(status) in DONE_STATES


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_records(path=None):
    path = Path(path or RECORDS)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("records", [])
    return data


def save_records(data, path=None):
    atomic_json_write(Path(path or RECORDS), data)


def record(slug, records=None, **fields):
    """Append/update one run record under both a thread lock and flock."""
    if os.environ.get("V2S_STORE", "").strip().lower() == "sqlite":
        # In SQLite mode the run row is the record; keep legacy meta for audit only.
        import store
        s = store.Store(store.DB_PATH)
        try:
            s.set_meta("record:" + str(slug), json.dumps(fields, sort_keys=True))
        finally:
            s.close()
        return {"slug": slug, **fields}
    path = Path(records or RECORDS)
    lock_path = path.with_name(".records.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with _RECORD_THREAD_LOCK, lock_path.open("a", encoding="utf-8") as lockfile:
        fcntl.flock(lockfile.fileno(), fcntl.LOCK_EX)
        try:
            data = load_records(path)
            rows = data["records"]
            row = next((r for r in rows if r.get("slug") == slug), None)
            if not row:
                row = {"slug": slug, "created": now_iso()}
                rows.append(row)
            row.update(fields)
            row["updated"] = now_iso()
            save_records(data, path)
            return row
        finally:
            fcntl.flock(lockfile.fileno(), fcntl.LOCK_UN)


def atomic_json_write(path: Path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, str(path))
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def atomic_write_text(path: Path, text):
    """Write text so a crash mid-write can never leave a half artifact behind."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, str(path))
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_json(path: Path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def slugify(text: str, maxlen: int = 60, fallback: str = "video") -> str:
    text = re.sub(r"[^\w\s-]", "", str(text).lower())
    text = re.sub(r"[\s_]+", "-", text).strip("-")
    return text[:maxlen].rstrip("-") or fallback


def trim_meta(raw: dict) -> dict:
    """Raw yt-dlp -J dump (can be 700KB) -> <=10KB contract fields."""
    desc = str(raw.get("description") or "")[:1500]
    meta = {
        "id": raw.get("id"),
        "title": raw.get("title"),
        "channel": raw.get("channel") or raw.get("uploader"),
        "duration": raw.get("duration"),
        "upload_date": raw.get("upload_date"),
        "language": raw.get("language") or raw.get("default_audio_language"),
        "tags": (raw.get("tags") or [])[:20],
        "description": desc,
        "webpage_url": raw.get("webpage_url"),
        "thumbnail": raw.get("thumbnail"),
        "availability": raw.get("availability"),
    }
    while len(json.dumps(meta, ensure_ascii=False)) > 10000 and meta["description"]:
        meta["description"] = meta["description"][: len(meta["description"]) // 2]
    return meta


def load_status(item: Path) -> dict:
    return read_json(Path(item) / "status.json", {}) or {}


def backup_before_overwrite(path):
    """Keep the previous version of any file we are about to replace."""
    path = Path(path)
    if not path.is_file():
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    dest = path.parent / "history" / stamp / path.name
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dest)
    return dest


def resolve_item_path(item, path):
    """Old status files hold absolute paths; new ones are item-relative."""
    candidate = Path(str(path or ""))
    return candidate if candidate.is_absolute() else Path(item) / candidate


def update_status(item: Path, change):
    """Read-modify-write status.json under a file lock (and a thread lock)."""
    item = Path(item)
    lock = item / "status.json.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    with _STATUS_THREAD_LOCK, lock.open("a", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            st = dict(change(load_status(item)))
            st["state"] = canonical_state(st.get("state"))
            st["updated"] = now_iso()
            hist = st.get("history", [])
            hist.append({"state": st["state"], "at": st["updated"]})
            st["history"] = hist[-50:]
            atomic_json_write(item / "status.json", st)
            # Write-through: status.json is the crash-recovery mirror; SQLite is
            # authoritative once V2S_STORE=sqlite. A sync failure propagates on
            # purpose: a silent stale DB would show the wrong state.
            if os.environ.get("V2S_STORE", "").strip().lower() == "sqlite":
                import store_write
                store_write.sync_run(item, st)
            return st
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def set_state(item: Path, state: str, **extra):
    return update_status(item, lambda st: {**st, **extra, "state": canonical_state(state)})


def find_by_video_id(library: Path, video_id: str):
    """Idempotency: same video id -> same item dir. Never -1/-2 duplicates."""
    library = Path(library)
    if not library.is_dir():
        return None
    for child in sorted(library.iterdir()):
        if not child.is_dir():
            continue
        st = load_status(child)
        if st.get("video_id") == video_id:
            return child
        for sub in sorted(child.iterdir()) if child.is_dir() else []:
            if sub.is_dir() and load_status(sub).get("video_id") == video_id:
                return sub
    return None


def list_items(library: Path) -> list:
    """Aggregate every status.json (top-level items + playlist children)."""
    library = Path(library)
    out = []
    if not library.is_dir():
        return out
    for child in sorted(library.iterdir()):
        if not child.is_dir() or child.name.startswith(".") or child.name in RESERVED_DIRS:
            continue
        st = load_status(child)
        if st:
            out.append(_row(child, st, None))
        # playlist parent: children live one level down
        for sub in sorted(child.iterdir()):
            if sub.is_dir():
                sst = load_status(sub)
                if sst:
                    out.append(_row(sub, sst, child.name))
        # playlist parent has playlist.json but often no status.json: show it as a group header
        pl_meta = read_json(child / "playlist.json", {})
        if isinstance(pl_meta, dict) and pl_meta:
            pseudo = {
                "title": pl_meta.get("title") or child.name,
                "state": "ready", "stage": "ready", "workflow": "A",
                "url": pl_meta.get("url"), "video_id": pl_meta.get("id"),
                "synthetic": True,
            }
            out.append(_row(child, pseudo, None))
    out.sort(key=lambda r: r.get("updated") or "", reverse=True)
    return out


def _thumbnail(item: Path, st: dict):
    """Thumbnail URL from stored yt-dlp metadata; no network call.

    Falls back to YouTube's deterministic hqdefault URL built from the video id
    so existing items still get a thumbnail without re-running yt-dlp.
    """
    url = st.get("thumbnail")
    if url:
        return url
    meta = read_json(item / "meta.json", {}) or {}
    url = meta.get("thumbnail")
    if url:
        return url
    vid = st.get("video_id") or meta.get("id")
    if vid:
        return f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"
    return None


def _row(item: Path, st: dict, parent) -> dict:
    pl = read_json(item / "playlist.json", {})
    children = pl.get("children", []) if isinstance(pl, dict) else []
    parent = parent or st.get("playlist_parent") or None
    state = effective_state(st)
    stage = st.get("stage")
    if not stage:
        stage = _STAGE_FOR_STATE.get(st.get("state") or state, "queued")
    return {
        "slug": item.name,
        "path": str(item),
        "parent": parent,
        "title": st.get("title") or item.name,
        "video_id": st.get("video_id"),
        "state": state,
        "stage": stage,
        "stage_inferred": not bool(st.get("stage")),
        "workflow": st.get("workflow", "A"),
        "track": st.get("track"),
        "group": st.get("group") or None,
        "bundle": st.get("bundle") or None,
        "input_files": [{"name": f.get("name"), "sha256": f.get("sha256")}
                         for f in (st.get("input_files") or [])],
        "outputs": [str(name) for name in (st.get("outputs") or [])],
        "engine": st.get("engine"),
        "output_type": st.get("output_type"),
        "output_file": st.get("output_file"),
        "transcript_lang": st.get("transcript_lang"),
        "duration": st.get("duration"),
        "updated": st.get("updated"),
        "url": st.get("url"),
        "error": st.get("error"),
        "retryable": st.get("retryable", False),
        "is_playlist": bool(children) or (item / "playlist.json").is_file(),
        "child_count": len(children),
        "has_blueprint": (item / "BLUEPRINT.md").exists(),
        "has_transcript": (item / "transcript.md").exists(),
        "thumbnail": _thumbnail(item, st),
        "synthetic": bool(st.get("synthetic")),
    }


def rollup_playlist(parent: Path):
    """Refresh playlist.json child states + INDEX.md."""
    parent = Path(parent)
    pl = read_json(parent / "playlist.json")
    if not pl:
        return
    counts = {}
    lines = [f"# {pl.get('title', parent.name)} — playlist index", ""]
    for ch in pl.get("children", []):
        cdir = parent / ch["slug"]
        st = load_status(cdir)
        state = effective_state(st)
        ch["state"] = state
        counts[state] = counts.get(state, 0) + 1
        bp = "BLUEPRINT.md" if (cdir / "BLUEPRINT.md").exists() else "—"
        lines.append(f"- **{ch.get('title', ch['slug'])}** — `{state}` — {bp}")
    pl["counts"] = counts
    pl["updated"] = now_iso()
    atomic_json_write(parent / "playlist.json", pl)
    atomic_write_text(parent / "INDEX.md", "\n".join(lines) + "\n")
