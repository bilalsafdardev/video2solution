"""video2solution — REST backend, mounted at /api/plugins/video2solution/.

Thin wrappers around tools.py / vslib (same code paths as the agent tools, so
surfaces cannot drift). Contract: handlers NEVER raise out to the client.
The desktop page's primary job trigger is host.composer.submit (Hermes is the
brain); POST /intake is the durable queue fallback + record.
"""
import json
import sys
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

_HERE = Path(__file__).resolve().parent.parent
for p in (str(_HERE), str(_HERE / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import vs_tools as T  # noqa: E402
import vslib as V  # noqa: E402

router = APIRouter()


def _safe(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except Exception as e:  # plugin contract: never raise out of a handler
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


@router.get("/library")
async def library(state: str = "", track: str = "", q: str = ""):
    def go():
        return json.loads(T.vs_library({"state": state or None, "track": track or None, "q": q or None}))
    return _safe(go)


@router.get("/status")
async def status(slug: str = ""):
    return _safe(lambda: json.loads(T.vs_status({"slug": slug})))


@router.get("/blueprint")
async def blueprint(slug: str = ""):
    def go():
        item = T._resolve(T._library(), slug)
        if item is None:
            return {"ok": False, "error": "item not found"}
        bp = item / "BLUEPRINT.md"
        if not bp.exists():
            return {"ok": False, "error": "no blueprint yet", "state": V.load_status(item).get("state")}
        return {"ok": True, "slug": slug, "markdown": bp.read_text(encoding="utf-8")[:300000]}
    return _safe(go)


@router.get("/transcript")
async def transcript(slug: str = ""):
    def go():
        item = T._resolve(T._library(), slug)
        if item is None:
            return {"ok": False, "error": "item not found"}
        tp = item / "transcript.md"
        if not tp.exists():
            return {"ok": False, "error": "no transcript"}
        return {"ok": True, "slug": slug, "markdown": tp.read_text(encoding="utf-8")[:300000]}
    return _safe(go)


class IntakeBody(BaseModel):
    url: str
    instructions: str = ""
    engine: str = "auto"


@router.post("/intake")
async def intake(body: IntakeBody):
    def go():
        lib = T._library()
        lib.mkdir(parents=True, exist_ok=True)
        qp = lib / "queue.json"
        queue = V.read_json(qp, []) or []
        entry = {"url": body.url, "instructions": body.instructions,
                 "engine": body.engine, "added": V.now_iso(), "state": "pending"}
        queue.append(entry)
        V.atomic_json_write(qp, queue)
        return {"ok": True, "queued": entry,
                "note": "Recorded. Hermes processes the queue when asked (skill video2solution:workflow)."}
    return _safe(go)


@router.get("/queue")
async def queue():
    return _safe(lambda: {"ok": True, "queue": V.read_json(T._library() / "queue.json", []) or []})


class TrackBody(BaseModel):
    slug: str
    track: str


@router.post("/track")
async def track(body: TrackBody):
    return _safe(lambda: json.loads(T.vs_set_track({"slug": body.slug, "track": body.track})))
