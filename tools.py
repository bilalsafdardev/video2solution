"""Tool handlers for video2solution. JSON strings out; NEVER raise out of a handler.

Library root: $VS_LIBRARY or ~/Projects/video2solution/library.
Handlers are library-scoped: slug resolution refuses traversal and only returns
folders inside the library that carry a status.json.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_SCRIPTS = _HERE / "scripts"
for p in (str(_HERE), str(_SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import vslib as V  # noqa: E402

TRACKS = {"build-spec", "study-notes", "study-pack", "playbook", "briefing"}


def _library() -> Path:
    return Path(os.environ.get("VS_LIBRARY", str(Path.home() / "Projects" / "video2solution" / "library"))).expanduser()


def _resolve(library: Path, slug: str):
    if not slug or "/" in slug or "\\" in slug or ".." in slug:
        return None
    cand = library / slug
    if cand.is_dir() and (cand / "status.json").exists():
        return cand
    try:
        for parent in sorted(library.iterdir()):
            if parent.is_dir():
                cand = parent / slug
                if cand.is_dir() and (cand / "status.json").exists():
                    return cand
    except OSError:
        pass
    return None


def _err(msg):
    return json.dumps({"ok": False, "error": str(msg)}, ensure_ascii=False)


def vs_ingest(params, **kwargs):
    try:
        url = str(params.get("url") or "").strip()
        if not url:
            return _err("url is required")
        lib = _library()
        lib.mkdir(parents=True, exist_ok=True)
        import ingest as I
        cmd = [sys.executable, str(_SCRIPTS / "ingest.py"), url, "--library", str(lib),
               "--engine", str(params.get("engine") or "auto")]
        if params.get("instructions"):
            cmd += ["--instructions", str(params["instructions"])]
        if params.get("force"):
            cmd.append("--force")
        if params.get("attachments"):
            cmd += ["--attach", *[str(a) for a in params["attachments"]]]
        if I.is_playlist_url(url) and not params.get("full"):
            cmd.append("--enum-only")
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=1800)
        lines = [l for l in p.stdout.strip().splitlines() if l.strip()]
        if lines:
            try:
                return json.dumps(json.loads(lines[-1]), ensure_ascii=False)
            except ValueError:
                pass
        return _err(f"ingest produced no result (rc={p.returncode}): {p.stderr[-400:]}")
    except subprocess.TimeoutExpired:
        return _err("ingest timed out (30 min); item state is resumable — check vs_status")
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def vs_library(params, **kwargs):
    try:
        rows = V.list_items(_library())
        state = params.get("state")
        track = params.get("track")
        q = (params.get("q") or "").lower()
        if state:
            rows = [r for r in rows if r["state"] == state]
        if track:
            rows = [r for r in rows if r["track"] == track]
        if q:
            rows = [r for r in rows if q in (r["title"] or "").lower()]
        return json.dumps({"ok": True, "count": len(rows), "items": rows}, ensure_ascii=False)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def vs_status(params, **kwargs):
    try:
        lib = _library()
        item = _resolve(lib, str(params.get("slug") or ""))
        if item is None:
            return _err("item not found (use vs_library for slugs)")
        files = sorted(f.name for f in item.iterdir())
        return json.dumps({
            "ok": True,
            "slug": item.name,
            "path": str(item),
            "status": V.load_status(item),
            "intake": V.read_json(item / "intake.json", {}),
            "files": files,
            "has_blueprint": (item / "BLUEPRINT.md").exists(),
            "has_transcript": (item / "transcript.md").exists(),
        }, ensure_ascii=False)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")


def vs_set_track(params, **kwargs):
    try:
        track = str(params.get("track") or "")
        if track not in TRACKS:
            return _err(f"track must be one of {sorted(TRACKS)}")
        item = _resolve(_library(), str(params.get("slug") or ""))
        if item is None:
            return _err("item not found")
        st = V.load_status(item)
        V.set_state(item, st.get("state", "queued"), track=track, track_override=True)
        return json.dumps({"ok": True, "slug": item.name, "track": track}, ensure_ascii=False)
    except Exception as e:
        return _err(f"{type(e).__name__}: {e}")
