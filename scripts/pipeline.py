#!/usr/bin/env python3
"""Workflow orchestrator for video2solution.

Workflow A: URL -> transcript -> instruction + documents -> executable prompt.
Workflow B: instruction + documents -> executable prompt (no transcription).

Stages are written to status.json after every step, so a stop never leaves a
half-state. The prompt-master block is local, stand-alone, and optional.
"""
import argparse
import fcntl
import json
import os
import signal
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import vslib as V          # noqa: E402
import ingest as I         # noqa: E402
import documents as D      # noqa: E402
import groups as G         # noqa: E402
import extract_intent as X # noqa: E402
import document_builder as DB # noqa: E402
import bundles as U        # noqa: E402

APP_ROOT = V.APP_ROOT
RECORDS = APP_ROOT / "data" / "records.json"
_RECORD_THREAD_LOCK = threading.Lock()
CURRENT = {"item": None, "library": None}


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_records():
    return V.load_records(RECORDS)


def save_records(data):
    V.save_records(data, RECORDS)


def record(slug, **fields):
    return V.record(slug, records=RECORDS, **fields)


def progress(message):
    print(f"[progress] {message}", flush=True)


def stop_handler(signum, frame):
    raise KeyboardInterrupt()


signal.signal(signal.SIGTERM, stop_handler)
signal.signal(signal.SIGINT, stop_handler)


def save_instruction(item, instruction):
    V.backup_before_overwrite(item / "instruction.txt")
    V.atomic_write_text(item / "instruction.txt", instruction)


BAD_CONVERSIONS = {"missing_tool", "empty", "timeout", "error"}


def conversion_warnings(entries):
    entries = list(entries or [])
    failed = [e for e in entries if e.get("convert_status") in BAD_CONVERSIONS]
    if not failed:
        return []
    detail = ", ".join(f"{e.get('name')} ({e.get('reason') or e.get('convert_status')})"
                       for e in failed)
    return [f"{len(failed)} of {len(entries)} files could not be read: {detail}"]


def saved_converted(item, entries):
    """Resolve both new item-relative and old absolute converted paths."""
    paths = []
    for entry in entries or []:
        if not entry.get("converted"):
            continue
        path = V.resolve_item_path(item, entry["converted"])
        if path.is_file():
            paths.append(str(path))
    return paths


def simple_prompt(item, instruction, workflow, docs=(), target="AI agent", deep=False,
                  output_type="auto", allow_ai=True):
    return DB.build(item, instruction, docs, target, workflow, deep=deep,
                    output_type=output_type, allow_ai=allow_ai)


def _pm_result(meta, default_engine="rule", output_file=None):
    output_type = meta.get("output_type") or meta.get("intent") or DB.PROMPT
    output_file = output_file or meta.get("output_file") or DB.OUTPUT_FILES.get(
        output_type, DB.OUTPUT_FILES[DB.PROMPT])
    return {"engine": meta.get("engine", default_engine),
            "intent": output_type, "output_type": output_type,
            "prompt": output_file, "output_file": output_file,
            "ai_error": meta.get("ai_error"),
            "extraction_engine": meta.get("extraction_engine"),
            "citations": meta.get("citations"),
            "warnings": meta.get("warnings"),
            "chunks": meta.get("chunks"),
            "provider": meta.get("provider"),
            "model": meta.get("model"),
            "prompt_version": meta.get("prompt_version"),
            "evidence_mode": meta.get("evidence_mode"),
            "source_sha256": meta.get("source_sha256")}


def run_prompt_master(item, instruction, docs, target, enabled, workflow="A", deep=False,
                      output_type="auto", allow_ai=True, template=None):
    if not enabled:
        text, meta = DB.build_meta(item, instruction, docs, target, workflow, deep=deep,
                                   output_type=output_type, allow_ai=allow_ai,
                                   template=template)
        if not DB.is_complete(text, meta["intent"]):
            raise RuntimeError("deliverable failed the completion check — not marked ready")
        output_file = DB.OUTPUT_FILES[meta["intent"]]
        V.backup_before_overwrite(item / output_file)
        V.atomic_write_text(item / output_file, text)
        return _pm_result(meta, output_file=output_file)
    resolved_type = DB.resolve_output_type(output_type, instruction)
    output_file = DB.OUTPUT_FILES[resolved_type]
    cmd = [sys.executable, str(SCRIPTS / "prompt_master.py"),
           "--item", str(item), "--instruction", str(item / "instruction.txt"),
           "--target", target, "--workflow", workflow, "--output-type", resolved_type,
           "--out", output_file]
    if deep:
        cmd.append("--deep")
    if docs:
        cmd += ["--docs", *map(str, docs)]
    import subprocess
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if p.returncode != 0:
        raise RuntimeError(f"prompt-master failed: {p.stderr[-400:]}")
    meta = {}
    for line in reversed(p.stdout.strip().splitlines()):
        try:
            meta = json.loads(line)
            break
        except ValueError:
            continue
    return _pm_result(meta, default_engine="prompt-master", output_file=output_file)


def process_one(url, instruction, workflow, engine, docs, use_pm, target,
                step, force, library, playlist_mode, deep=False, output_type="auto",
                playlist_parent=None, group=None, group_kind=None, slug=None, template=None):
    if url and not V.valid_youtube_url(url):
        return {"ok": False, "error": "invalid YouTube URL", "reason": "invalid YouTube URL"}
    library = Path(library)
    output_type = DB.resolve_output_type(output_type, instruction)
    group = str(group or "").strip()[:120] or None
    bundle_title = None
    if workflow == "B":
        group = None
        bundle_title = U.title_for(instruction)
    elif group:
        G.ensure(group, group_kind or "videos")
    duplicate = False
    prior, existing = {}, False
    if workflow == "A" and url and step not in ("all", "transcribe") and slug:
        # A slug rerun is local: no metadata call, no network.
        item = library / Path(slug).name
        if not item.is_dir():
            return {"ok": False, "error": "item not found"}
        V.set_state(item, V.load_status(item).get("state", "queued"),
                    output_type=output_type,
                    **({"playlist_parent": playlist_parent} if playlist_parent else {}))
        result = {"ok": True, "slug": item.name, "duplicate": False, "step": step}
    elif workflow == "A" and url:
        progress("Reading video details")
        meta = I.yt_meta(url)
        vid = meta.get("id")
        existing = V.find_by_video_id(library, vid) if vid else None
        if step in ("all", "transcribe"):
            completed = bool(existing and V.load_status(existing).get("state") in V.DONE_STATES)
            duplicate = bool(completed and not force)
            if duplicate:
                item = existing
                V.set_state(item, V.load_status(item).get("state", "understanding"),
                            stage="documents" if step == "all" else "transcribing",
                            workflow="A", duplicate="video-url", error=None,
                            output_type=output_type,
                            **({"playlist_parent": playlist_parent} if playlist_parent else {}))
                result = {"ok": True, "slug": item.name, "duplicate": True,
                          "reason": "already transcribed — redo with force"}
            else:
                progress("Checking captions and transcribing audio")
                res = I.ingest_single(url, library, engine=engine, instructions=instruction,
                                      force=force, attachments=(), meta=meta,
                                      playlist_parent=playlist_parent)
                if not res.get("ok"):
                    return res
                progress("Transcript ready")
                item = library / res["slug"]
                V.set_state(item, res["state"], stage="transcribing", workflow="A",
                            duplicate=False, error=None,
                            output_type=output_type, group=group,
                            **({"playlist_parent": playlist_parent} if playlist_parent else {}))
                result = {"ok": True, "slug": item.name, "duplicate": False, "engine": res.get("engine")}
            if step == "transcribe":
                record(item.name, workflow="A", stage="transcribing", url=url, removed=False)
                return result
        else:
            # Step rerun (documents / prompt): reuse the existing transcript, never re-ingest.
            if not existing:
                return {"ok": False, "error": "no transcribed item found for this URL"}
            item = existing
            V.set_state(item, V.load_status(item).get("state", "queued"),
                        output_type=output_type,
                        **({"playlist_parent": playlist_parent} if playlist_parent else {}))
            result = {"ok": True, "slug": item.name, "duplicate": False, "step": step}
    else:
        progress("Preparing uploaded files")
        slug = slug or f"{V.slugify(instruction[:60])}-direct"
        item = library / Path(slug).name
        existing = item.is_dir()
        prior = V.load_status(item) if existing else {}
        duplicate = existing and not force and (item / "instruction.txt").is_file()
        item.mkdir(parents=True, exist_ok=True)
        if existing:
            # A rerun keeps the saved bundle, title, group and outputs until success.
            V.set_state(item, prior.get("state", "queued"), stage="documents",
                        workflow="B", duplicate=duplicate, error=None,
                        output_type=output_type,
                        **({"playlist_parent": playlist_parent} if playlist_parent else {}))
        else:
            V.set_state(item, "queued", stage="documents", workflow="B",
                        url=None, instructions=instruction, removed=False,
                        title=bundle_title or (instruction.strip()[:80] or item.name),
                        output_type=output_type, bundle="documents",
                        input_files=[], outputs=[], group=group,
                        **({"playlist_parent": playlist_parent} if playlist_parent else {}))
        result = {"ok": True, "slug": item.name, "duplicate": duplicate,
                  "reason": "same instruction already exists — redo with force" if duplicate else None}
        if step == "transcribe":
            return result

    CURRENT["item"] = item
    item.mkdir(parents=True, exist_ok=True)
    save_instruction(item, instruction)

    if step in ("all", "documents"):
        progress("Extracting supporting documents")
        warnings = []
        entries, dup_docs, registered = [], [], []
        if workflow == "B":
            saved = list(prior.get("input_files") or []) if existing else []
            if docs:
                registered = U.store(item, docs)
                known = {str(e.get("sha256")) for e in saved if e.get("sha256")}
                entries = saved + [e for e in registered
                                   if not e.get("sha256") or e["sha256"] not in known]
            else:
                entries = saved
        else:
            for doc in docs:
                entry, dup = D.register(doc, owner=item.name, force=force, topic=group)
                registered.append(entry)
                entries.append({"id": entry["id"], "name": entry["name"], "type": entry["type"]})
                if dup:
                    dup_docs.append(entry["id"])
        converted = saved_converted(item, entries if workflow == "B" else registered)
        warnings = conversion_warnings(registered if workflow == "B" else [])
        if workflow == "B" and docs and not converted:
            reason = "; ".join(str(e.get("reason") or e.get("convert_status") or "unreadable")
                               for e in registered) or "no usable text in any upload"
            raise RuntimeError("no source file could be read: " + reason)
        V.set_state(item, "understanding", stage="documents", workflow=workflow,
                    documents=entries, duplicate_docs=dup_docs,
                    duplicate=duplicate or bool(dup_docs), error=None,
                    warnings=warnings,
                    input_files=entries if workflow == "B" else [],
                    bundle="documents" if workflow == "B" else None,
                    group=group,
                    output_type=output_type,
                    **({"playlist_parent": playlist_parent} if playlist_parent else {}))
        result.update({"documents": entries, "duplicate_docs": dup_docs})
        if step == "documents":
            record(item.name, workflow=workflow, stage="documents", url=url, removed=False)
            return result

    if step in ("all", "prompt"):
        progress("Building Markdown deliverable")
        status_warnings = list(V.load_status(item).get("warnings") or [])
        if step == "prompt":
            saved = V.load_status(item)
            if workflow == "B":
                entries = saved.get("input_files") or []
                converted = saved_converted(item, entries)
                status_warnings += conversion_warnings(entries)
            else:
                converted = []
                saved_ids = {entry.get("id") for entry in saved.get("documents", [])}
                for entry in D.list_documents():
                    converted_path = entry.get("converted")
                    if entry.get("id") in saved_ids and converted_path:
                        path = V.resolve_item_path(item, converted_path)
                        if path.is_file():
                            converted.append(str(path))
        pm = run_prompt_master(item, instruction, converted, target, use_pm, workflow, deep,
                               output_type, template=template)
        state_fields = {"prompt": pm["prompt"], "output_file": pm["output_file"],
                        "output_type": pm["output_type"], "error": None, "deep": bool(deep)}
        for key in ("provider", "model", "prompt_version", "evidence_mode", "source_sha256"):
            if pm.get(key):
                state_fields[key] = pm[key]
        combined_warnings = list(dict.fromkeys(
            status_warnings
            + (warnings if step in ("all", "documents") else [])
            + list(pm.get("warnings") or [])))
        if combined_warnings:
            state_fields["warnings"] = combined_warnings
        if pm.get("citations"):
            state_fields["citations"] = pm["citations"]
        if pm.get("chunks"):
            state_fields["chunks_done"] = pm["chunks"].get("chunks_done")
            state_fields["chunks_total"] = pm["chunks"].get("chunks_total")
            state_fields["extraction_engine"] = pm.get("extraction_engine")
        bundle_fields = {}
        if workflow == "B":
            bundle_fields = {
                "bundle": "documents",
                "input_files": V.load_status(item).get("input_files") or [],
                "outputs": [pm["output_file"]],
            }
        V.set_state(item, "blueprint-ready", stage="ready", workflow=workflow,
                    group=group, **bundle_fields, **state_fields)
        result.update({"prompt": pm["prompt"], "prompt_engine": pm["engine"],
                       "output_file": pm["output_file"], "output_type": pm["output_type"],
                       "prompt_ai_error": pm.get("ai_error"),
                       "extraction_engine": pm.get("extraction_engine"),
                       "chunks": pm.get("chunks"), "citations": pm.get("citations"),
                       "warnings": pm.get("warnings"), "state": "ready"})

    progress("Saving result to your library")
    record(item.name, workflow=workflow, stage="ready", url=url,
           instruction=instruction[:300], removed=False)
    return result


def run(args):
    if getattr(args, "url", "") and not V.valid_youtube_url(args.url):
        return {"ok": False, "error": "invalid YouTube URL"}
    library = Path(args.library)
    library.mkdir(parents=True, exist_ok=True)
    if args.is_playlist and I.is_playlist_url(args.url):
        pl = I.yt_playlist(args.url)
        entries = pl.get("entries") or []
        if not entries:
            return {"ok": False, "error": "playlist has no readable entries"}
        playlist_slug = f"{V.slugify(pl.get('title') or 'playlist')}-pl-{pl.get('id') or 'unknown'}"
        parent = library / playlist_slug
        parent.mkdir(parents=True, exist_ok=True)
        children = []
        for entry in entries:
            video_id = entry.get("id")
            video_url = entry.get("url") or f"https://www.youtube.com/watch?v={video_id}"
            if not str(video_url).startswith("http"):
                video_url = f"https://www.youtube.com/watch?v={video_url}"
            child_slug = f"{V.slugify(entry.get('title') or video_id)}-{video_id or 'unknown'}"
            child = parent / child_slug
            child.mkdir(parents=True, exist_ok=True)
            if not V.load_status(child):
                V.set_state(child, "queued", video_id=video_id, title=entry.get("title"),
                            duration=entry.get("duration"), url=video_url)
            children.append({"video_id": video_id, "title": entry.get("title"),
                             "url": video_url, "slug": child_slug,
                             "state": V.load_status(child).get("state", "queued")})
        V.atomic_json_write(parent / "playlist.json", {
            "id": pl.get("id"), "title": pl.get("title"), "url": args.url,
            "children": children, "created": now(),
        })

        def payload(entry):
            video_id = entry.get("id")
            url = entry.get("url") or f"https://www.youtube.com/watch?v={video_id}"
            if not str(url).startswith("http"):
                url = f"https://www.youtube.com/watch?v={url}"
            return dict(url=url, instruction=args.instruction or entry.get("title", ""),
                        workflow=args.workflow, engine=args.engine, docs=args.docs,
                        use_pm=args.use_prompt_master, target=args.target, step=args.step,
                        force=args.force, library=parent, playlist_mode=args.playlist_mode,
                        deep=getattr(args, "deep", False),
                        output_type=getattr(args, "output_type", "auto"),
                        template=getattr(args, "template", ""),
                        playlist_parent=parent.name,
                        group=getattr(args, "group", None),
                        group_kind=getattr(args, "group_kind", None))

        if args.playlist_mode == "sequential":
            results = [process_one(**payload(entry)) for entry in entries]
        else:
            with ThreadPoolExecutor(max_workers=3) as pool:
                results = list(pool.map(lambda entry: process_one(**payload(entry)), entries))
        V.rollup_playlist(parent)
        return {"ok": all(result.get("ok") for result in results), "playlist": True,
                "slug": parent.name, "path": str(parent), "count": len(results),
                "results": results}
    return process_one(args.url, args.instruction, args.workflow, args.engine,
                       args.docs, args.use_prompt_master, args.target, args.step,
                       args.force, library, args.playlist_mode, getattr(args, "deep", False),
                       getattr(args, "output_type", "auto"),
                       template=getattr(args, "template", ""),
                       group=getattr(args, "group", None),
                       group_kind=getattr(args, "group_kind", None),
                       slug=getattr(args, "slug", None) or None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="")
    ap.add_argument("--slug", default="")
    ap.add_argument("--instruction", required=True)
    ap.add_argument("--workflow", choices=["A", "B"], default="A")
    ap.add_argument("--engine", default="auto")
    ap.add_argument("--docs", nargs="*", default=[])
    ap.add_argument("--use-prompt-master", action="store_true")
    ap.add_argument("--target", default="AI agent")
    ap.add_argument("--group", default="",
                    help="topic group for this run; documents and items share it")
    ap.add_argument("--group-kind", default="",
                    choices=("", *G.KINDS))
    ap.add_argument("--output-type", choices=("auto", *DB.OUTPUT_TYPES), default="auto")
    ap.add_argument("--step", choices=["all", "transcribe", "documents", "prompt"], default="all")
    ap.add_argument("--playlist-mode", choices=["parallel", "sequential"], default="parallel")
    ap.add_argument("--is-playlist", action="store_true")
    ap.add_argument("--template", default="", help="optional template name (hermes-vault)")
    ap.add_argument("--deep", action="store_true",
                    help="chunked extraction into per-chunk .md evidence, then compile")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--library", default=str(V.DEFAULT_LIBRARY))
    args = ap.parse_args()
    try:
        result = run(args)
    except KeyboardInterrupt:
        item = CURRENT.get("item")
        if item:
            V.set_state(item, "cancelled", stage="cancelled", error="stopped by user", retryable=True)
        result = {"ok": False, "cancelled": True, "slug": item.name if item else None}
    except Exception as exc:
        item = CURRENT.get("item")
        if item:
            V.set_state(item, "failed", stage="failed", error=str(exc)[:500], retryable=True)
        result = {"ok": False, "error": str(exc)[:500]}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
