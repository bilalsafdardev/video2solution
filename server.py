#!/usr/bin/env python3
"""video2solution — local on-demand mini-app backend.

One project directory. No daemon, no cloud, no auth. Jobs are cancellable.
Adds Workflow A/B pipeline, stage badges, document library, duplicate detection,
recoverable Remove (moves to trash/), and static component serving.
"""
import functools
import hashlib
import io
import json
import mimetypes
import os
import queue
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import zipfile
from email.parser import BytesParser
from email.policy import default as email_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

APP = Path(__file__).resolve().parent
SCRIPTS = APP / "scripts"
sys.path.insert(0, str(SCRIPTS))
import vslib as V  # noqa: E402
import documents as D  # noqa: E402
import groups as G     # noqa: E402
import trash as T      # noqa: E402  # type: ignore
import bundles as U    # noqa: E402  # type: ignore
import readstore as RS  # noqa: E402  # type: ignore

LIB = V.DEFAULT_LIBRARY
TOKEN = secrets.token_urlsafe(32)
PORT = int(os.environ.get("V2S_PORT", "8765"))
MAX_JSON_BYTES = 1024 * 1024
# Read and drop at most this much of a rejected body so the client can finish
# sending and actually read our 413/415 instead of getting a broken pipe.
MAX_DRAIN_BYTES = 2 * 1024 * 1024
CSP = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'"


class RequestError(Exception):
    """A client error with a JSON status code, never a dropped connection."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def guarded(handler):
    """Host, origin and token checks plus a JSON 500 for unexpected errors."""
    @functools.wraps(handler)
    def wrapped(self, *args, **kwargs):
        try:
            port = self.server.server_address[1]
            host = self.headers.get("Host", "")
            if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                return self.send_json(403, {"ok": False, "error": "host not allowed"})
            if self.command in ("POST", "DELETE"):
                origin = self.headers.get("Origin")
                if origin and origin not in (f"http://127.0.0.1:{port}",
                                             f"http://localhost:{port}"):
                    return self.send_json(403, {"ok": False, "error": "origin not allowed"})
                if not secrets.compare_digest(str(self.headers.get("X-V2S-Token") or ""), TOKEN):
                    return self.send_json(403, {"ok": False, "error": "token required"})
            return handler(self, *args, **kwargs)
        except RequestError as exc:
            return self.send_json(exc.code, {"ok": False, "error": str(exc)})
        except Exception:
            traceback.print_exc()
            try:
                return self.send_json(500, {"ok": False, "error": "internal server error"})
            except Exception:
                return None
    return wrapped


MAX_FILES = 20
MAX_BYTES = 50 * 1024 * 1024
MAX_REQUEST_BYTES = MAX_BYTES + 1024 * 1024
OUTPUT_FILES = ("GUIDE.md", "DIRECTIVE.md", "NOTE.md", "PROMPT.md")
OUTPUT_TYPES = ("auto", "guide", "directive", "note", "prompt")
JOBS = {}
JLOCK = threading.Lock()
LAST_SWEEP = None
NEXT_SWEEP = None
SUBSCRIBERS = []
SUBSCRIBER_LOCK = threading.Lock()


def validate_upload_files(files):
    if len(files) > MAX_FILES:
        return f"max {MAX_FILES} files"
    if sum(len(payload) for _, payload in files) > MAX_BYTES:
        return "attachments exceed 50 MB cap"
    return None


def static_asset_path(rel):
    """Return an app asset only; never expose library or project data via /static."""
    parts = Path(rel).parts
    if ".." in parts or Path(rel).is_absolute():
        return None
    js = Path(rel).suffix.lower() == ".js"
    svg = Path(rel).suffix.lower() == ".svg"
    allowed = rel in {"app.js", "style.css"} or (
        len(parts) == 2 and parts[0] == "components" and js) or (
        # Vendored third-party builds (pinned, committed, no build step).
        len(parts) == 3 and parts[0] == "vendor" and parts[1] in {"vue", "react"} and js) or (
        len(parts) == 2 and parts[0] == "assets" and svg)
    if not allowed:
        return None
    path = (APP / rel).resolve()
    try:
        path.relative_to(APP.resolve())
    except ValueError:
        return None
    if rel.startswith("components/"):
        try:
            path.relative_to((APP / "components").resolve())
        except ValueError:
            return None
    if rel.startswith("assets/"):
        try:
            path.relative_to((APP / "assets").resolve())
        except ValueError:
            return None
    return path if path.is_file() else None


def item_file_path(item, rel):
    """Resolve a listed item file without allowing traversal or symlink escape."""
    if not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
        return None
    root = Path(item).resolve()
    path = (root / rel).resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return None
    return path if path.is_file() else None


def document_text_path(entry):
    """Return only a registered conversion inside the managed document store."""
    converted = entry.get("converted")
    if not converted:
        return None
    path = (APP / converted).resolve()
    root = D.DOCS_DIR.resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return None
    return path if path.is_file() else None


def manual_text():
    """Return the user manual text, or None if it is missing."""
    path = APP / "docs" / "USER-MANUAL.md"
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def find_item(slug):
    if not slug or "/" in slug or "\\" in slug or ".." in slug:
        return None
    direct = LIB / slug
    if direct.is_dir():
        return direct
    for child in sorted(LIB.iterdir()):
        nested = child / slug
        if child.is_dir() and nested.is_dir():
            return nested
    return None


def find_item_by_url(url):
    if not url:
        return None
    for child in sorted(LIB.iterdir()):
        if not child.is_dir() or child.name in V.RESERVED_DIRS:
            continue
        if V.load_status(child).get("url") == url:
            return child
        for sub in sorted(child.iterdir()):
            if sub.is_dir() and V.load_status(sub).get("url") == url:
                return sub
    return None


def legacy_bundle_files(item, existing_names=None):
    """Show run-owned registry documents in the item Files tab.

    Legacy Workflow B runs kept inputs here as one bundle. Workflow A uploads
    live in the same registry, so both workflows expose them on the item.
    Documents stay hidden from the standalone Document Library.
    """
    state = V.load_status(item)
    workflow = state.get("workflow")
    if workflow not in ("A", "B"):
        return []
    if workflow == "B" and state.get("input_files"):
        return []
    known: set[str] = set(existing_names or ())
    out = []
    for d in D.list_documents():
        if d.get("owner") != item.name:
            continue
        name = str(d.get("name") or "")
        if name in known:
            continue
        out.append({"name": name, "bytes": int(d.get("bytes") or 0),
                    "path": "inputs/" + name, "docId": d.get("id")})
        known.add(name)
    return out


def item_files(item):
    out = []
    for folder in ("inputs", "attachments"):
        d = item / folder
        if d.is_dir():
            out += [{"name": p.name, "bytes": p.stat().st_size,
                     "path": f"{folder}/{p.name}"} for p in sorted(d.iterdir()) if p.is_file()]
    for name in (*OUTPUT_FILES, "transcript.md", "BLUEPRINT.md"):
        p = item / name
        if p.is_file():
            out.append({"name": name, "bytes": p.stat().st_size, "path": name})
    out += legacy_bundle_files(item, {entry["name"] for entry in out})
    return out


def make_job_id(url, slug=None):
    return slug or "j-" + hashlib.sha1((url or str(time.time())).encode()).hexdigest()[:10]


def job_view(jid):
    with JLOCK:
        job = JOBS.get(jid)
        if not job:
            return None
        data = {k: job.get(k) for k in
                ("id", "state", "url", "slug", "cancelled", "started", "finished", "result")}
        data["log"] = job["lines"][-12:]
    if not data["slug"] and data.get("url"):
        item = find_item_by_url(data["url"])
        if item:
            data["slug"] = item.name
            with JLOCK:
                job["slug"] = item.name
    return data


def mark_cancelled(url):
    item = find_item_by_url(url)
    if not item:
        return
    st = V.load_status(item)
    if V.effective_state(st) in ("queued", "running"):
        V.set_state(item, "cancelled", stage="cancelled", error="stopped by user", retryable=True)


def publish(event, data):
    """Push an event to every SSE subscriber (best effort)."""
    with SUBSCRIBER_LOCK:
        subs = list(SUBSCRIBERS)
    for q in subs:
        try:
            q.put_nowait((event, data))
        except queue.Full:
            pass


def watch_job(jid):
    with JLOCK:
        job = JOBS[jid]
    proc = job["proc"]
    lines = []
    for raw in proc.stdout:
        line = raw.rstrip()
        lines.append(line)
        with JLOCK:
            job["lines"] = (job["lines"] + [line])[-30:]
        if line.startswith("[progress] "):
            publish("progress", {"id": jid, "message": line[len("[progress] "):]})
    rc = proc.wait()
    result = None
    for line in reversed(lines):
        if line.lstrip().startswith("{"):
            try:
                result = json.loads(line)
                break
            except ValueError:
                continue
    if job.get("cleanup"):
        shutil.rmtree(job["cleanup"], ignore_errors=True)
    if job.get("cancelled"):
        state = "cancelled"
    elif result and result.get("ok"):
        state = "done"
    else:
        state = "failed"
        if not result:
            result = {"ok": False, "error": f"pipeline exited {rc} without a result"}
    with JLOCK:
        job.update(state=state, result=result, finished=time.time())
        if result and result.get("slug"):
            job["slug"] = result["slug"]
    publish("job", job_view(jid))
    if state == "cancelled":
        mark_cancelled(job.get("url"))
    with JLOCK:
        for k in [k for k, v in JOBS.items() if v.get("finished") and time.time() - v["finished"] > 3600]:
            JOBS.pop(k, None)


def build_command(fields, attachments, force):
    cmd = [sys.executable, str(SCRIPTS / "pipeline.py")]
    url = str(fields.get("url") or "").strip()
    if url and not V.valid_youtube_url(url):
        return None
    instruction = str(fields.get("instruction") or fields.get("instructions") or "")
    cmd += ["--instruction", instruction]
    for key, flag in (("url", "--url"), ("workflow", "--workflow"), ("engine", "--engine"),
                      ("target", "--target"), ("step", "--step"),
                      ("slug", "--slug"),
                      ("output_type", "--output-type"),
                      ("template", "--template"),
                      ("playlist_mode", "--playlist-mode"),
                      ("group", "--group"), ("group_kind", "--group-kind")):
        if fields.get(key):
            cmd += [flag, str(fields[key])]
    if fields.get("deep"):
        cmd.append("--deep")
    if str(fields.get("is_playlist", "")).lower() in ("1", "true", "on", "yes"):
        cmd.append("--is-playlist")
    if attachments:
        cmd += ["--docs", *attachments]
    if force or str(fields.get("force", "")).lower() in ("1", "true", "on", "yes"):
        cmd.append("--force")
    return cmd


def start_job(fields, files=(), slug=None, force=False):
    key = str(fields.get("url") or fields.get("instruction") or fields.get("instructions") or time.time())
    if not (fields.get("url") or fields.get("instruction") or fields.get("instructions")):
        return {"ok": False, "error": "a URL or instruction is required"}
    if fields.get("url") and not V.valid_youtube_url(fields["url"]):
        return {"ok": False, "error": "invalid YouTube URL"}
    jid = make_job_id(key, slug)
    with JLOCK:
        running = JOBS.get(jid)
        if running and running["state"] == "running":
            return {"ok": False, "error": "a run for this item is already active", "job": jid}
    cleanup = None
    attachments = []
    if files:
        cleanup = tempfile.mkdtemp(prefix="v2s-upload-")
        for name, payload in files:
            path = Path(cleanup) / Path(name).name
            path.write_bytes(payload)
            attachments.append(str(path))
    cmd = build_command(fields, attachments, force)
    if not cmd:
        if cleanup:
            shutil.rmtree(cleanup, ignore_errors=True)
        return {"ok": False, "error": "invalid command"}
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, bufsize=1, start_new_session=True)
    except OSError as exc:
        if cleanup:
            shutil.rmtree(cleanup, ignore_errors=True)
        return {"ok": False, "error": f"could not start pipeline: {exc}"}
    job = {"id": jid, "url": str(fields.get("url") or ""), "slug": slug, "state": "running",
           "cancelled": False, "started": time.time(), "finished": None, "proc": proc,
           "lines": [], "result": None, "cleanup": cleanup}
    with JLOCK:
        JOBS[jid] = job
    threading.Thread(target=watch_job, args=(jid,), daemon=True).start()
    publish("job", {"id": jid, "slug": slug, "state": "running"})
    return {"ok": True, "job": jid, "state": "running", "url": job["url"], "slug": slug}


def stop_job(jid):
    with JLOCK:
        job = JOBS.get(jid)
        if not job and jid:
            job = next((j for j in JOBS.values() if j.get("slug") == jid), None)
        if not job or job["state"] != "running":
            return {"ok": False, "error": "no active run to stop"}
        job["cancelled"] = True
        pid = job["proc"].pid
    slug = job.get("slug")
    if slug:
        item = LIB / slug
        if item.is_dir():
            V.set_state(item, "cancelled", stage="cancelled",
                        error="stopped by user", retryable=True)
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass

    def hard_kill():
        time.sleep(4)
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    threading.Thread(target=hard_kill, daemon=True).start()
    publish("job", {"id": job["id"], "slug": job.get("slug"), "state": "stopping"})
    return {"ok": True, "job": job["id"], "state": "stopping"}


def retry_fields(slug):
    item = find_item(slug)
    if not item:
        return None
    st = V.load_status(item)
    intake = V.read_json(item / "intake.json", {}) or {}
    instr_file = item / "instruction.txt"
    instruction = instr_file.read_text(encoding="utf-8") if instr_file.is_file() else intake.get("instructions", "")
    transcript = (item / "transcript.md").is_file()
    saved_files = st.get("input_files") or []
    step = "prompt" if transcript or saved_files else "all"
    return {"url": intake.get("url") or st.get("url") or "", "instruction": instruction,
            "instructions": instruction, "workflow": st.get("workflow", "A"),
            "slug": item.name,
            "engine": intake.get("engine_requested") or st.get("engine") or "auto",
            "deep": bool(st.get("deep")), "step": step,
            "output_type": st.get("output_type", "auto")}


class Handler(BaseHTTPRequestHandler):
    # HTTP/1.1 keep-alive so the SSE stream (/api/events) can stay open.
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print(f"[v2s] {fmt % args}", flush=True)

    def end_headers(self):
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def send_json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_zip(self, name, entries):
        """entries: [(archive_name, source_path)] — streamed as an attachment."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            for arcname, path in entries:
                if path.is_file():
                    archive.write(path, arcname)
        body = buffer.getvalue()
        self.send_response(200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Disposition",
                         f'attachment; filename="{name.replace(chr(34), "")}.zip"')
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def stream_events(self):
        """text/event-stream: one SSE connection per browser tab."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        q = queue.Queue(maxsize=256)
        with SUBSCRIBER_LOCK:
            SUBSCRIBERS.append(q)
        try:
            self.wfile.write(b"event: hello\ndata: {}\n\n")
            self.wfile.flush()
            while True:
                try:
                    event, data = q.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    continue
                payload = json.dumps(data, ensure_ascii=False).replace("\n", " ")
                self.wfile.write(f"event: {event}\ndata: {payload}\n\n".encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            with SUBSCRIBER_LOCK:
                try:
                    SUBSCRIBERS.remove(q)
                except ValueError:
                    pass

    def discard_body(self, length):
        """Read and drop a rejected request body so the client sees the error.

        Without this, answering 413/415 while the client is still writing makes
        the client fail with a broken pipe and never read the status.
        """
        remaining = max(0, int(length or 0))
        budget = MAX_DRAIN_BYTES
        while remaining > 0 and budget > 0:
            chunk = self.rfile.read(min(65536, remaining, budget))
            if not chunk:
                break
            remaining -= len(chunk)
            budget -= len(chunk)
        if remaining > 0:
            self.close_connection = True

    def body_json(self):
        ctype = str(self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            raise RequestError(415, "application/json required")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise RequestError(400, "invalid content length")
        if length > MAX_JSON_BYTES:
            self.discard_body(length)
            raise RequestError(413, "JSON body exceeds 1 MiB")
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, UnicodeDecodeError):
            raise RequestError(400, "malformed JSON")
        if not isinstance(data, dict):
            raise RequestError(400, "a JSON object is required")
        return data

    def parse_multipart(self):
        ctype = self.headers.get("Content-Type", "")
        if "multipart/form-data" not in ctype or "boundary=" not in ctype:
            raise ValueError("multipart/form-data required")
        length = int(self.headers.get("Content-Length", 0))
        if length > MAX_REQUEST_BYTES:
            raise ValueError("request too large (50 MB files plus multipart overhead)")
        ctype = ctype.split("boundary=", 1)[1].strip().strip('"')
        raw = b"MIME-Version: 1.0\r\nContent-Type: multipart/form-data; boundary=\"" + ctype.encode() + b"\"\r\n\r\n" + self.rfile.read(length)
        msg = BytesParser(policy=email_policy).parsebytes(raw)
        fields, files = {}, []
        for part in msg.iter_parts():
            name = part.get_param("name", header="content-disposition")
            filename = part.get_filename()
            if not name:
                continue
            payload = part.get_payload(decode=True) or b""
            if filename:
                files.append((Path(filename).name, payload))
            else:
                fields[name] = payload.decode("utf-8", "replace")
        return fields, files

    @guarded
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/events":
            return self.stream_events()
        if u.path == "/":
            body = (APP / "index.html").read_bytes()
            tag = f'<meta name="v2s-token" content="{TOKEN}">'.encode()
            body = body.replace(b"</head>", tag + b"</head>")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path.startswith("/static/"):
            rel = unquote(u.path[len("/static/"):])
            path = static_asset_path(rel)
            if not path:
                return self.send_json(404, {"ok": False, "error": "not found"})
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "text/plain")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == "/api/library":
            rows = RS.library_rows(LIB, RS.db_path()) if RS.enabled() else V.list_items(LIB)
            legacy = D.list_documents()
            for row in rows:
                if row.get("workflow") != "B" or row.get("input_files"):
                    continue
                files = [{"name": d.get("name"), "sha256": d.get("sha256")}
                         for d in legacy if d.get("owner") == row.get("slug")]
                if files:
                    row["bundle"] = "documents"
                    row["input_files"] = files
            return self.send_json(200, {"ok": True, "items": rows, "count": len(rows)})
        if u.path == "/api/documents":
            if RS.enabled():
                docs = RS.documents_rows(LIB, APP / "data", RS.db_path())
            else:
                owners = {str(r.get("slug") or "") for r in V.list_items(LIB)}
                docs = [d for d in D.list_documents()
                        if not d.get("owner") or d.get("owner") not in owners]
            return self.send_json(200, {"ok": True, "documents": docs})
        if u.path == "/api/groups":
            return self.send_json(200, {"ok": True, "groups": G.list_groups()})
        if u.path == "/api/files.zip":
            zip_slug = parse_qs(u.query).get("slug", [""])[0]
            zip_item = find_item(zip_slug)
            if not zip_item:
                return self.send_json(404, {"ok": False, "error": "item not found"})
            entries = [(row["path"], item_file_path(zip_item, row["path"]))
                       for row in item_files(zip_item)]
            return self.send_zip(zip_slug or "files", entries)
        if u.path == "/api/documents.zip":
            topic = parse_qs(u.query).get("group", [""])[0].strip()
            rows = [d for d in D.list_documents()
                    if not topic or (d.get("topic") or "") == topic]
            entries = []
            for row in rows:
                path = APP / row["path"]
                entries.append((row["name"], path))
            return self.send_zip(topic or "documents", entries)
        if u.path == "/api/document-file":
            doc_id = parse_qs(u.query).get("id", [""])[0]
            entry = next((d for d in D.list_documents() if d.get("id") == doc_id), None)
            path = APP / entry["path"] if entry else None
            if not path or not path.is_file():
                return self.send_json(404, {"ok": False, "error": "file not found"})
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type",
                             mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            safe_name = entry.get("name") or path.name if entry else path.name
            safe = safe_name.replace('"', "").replace("\r", "").replace("\n", "")
            self.send_header("Content-Disposition", f'attachment; filename="{safe}"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if u.path == "/api/document":
            doc_id = parse_qs(u.query).get("id", [""])[0]
            entry = next((d for d in D.list_documents() if d.get("id") == doc_id), None)
            path = document_text_path(entry) if entry else None
            if not path:
                return self.send_json(404, {"ok": False, "error": "converted document text not found"})
            return self.send_json(200, {"ok": True, "id": doc_id,
                                        "text": path.read_text(encoding="utf-8", errors="replace")[:500000]})
        if u.path == "/api/badges":
            return self.send_json(200, {"ok": True, "stages": V.STAGE_LABELS,
                                        "states": {s: s.replace("-", " ").title() for s in V.STATES}})
        if u.path == "/api/manual":
            text = manual_text()
            if text is None:
                return self.send_json(404, {"ok": False, "error": "manual not found"})
            return self.send_json(200, {"ok": True, "text": text,
                                        "path": "docs/USER-MANUAL.md"})
        if u.path == "/api/trash":
            cfg = T.settings()
            data = T.listing()
            data.update({"ok": True, "candidates": T.candidates(),
                         "files": T.all_files(), "settings": cfg,
                         "last_sweep": LAST_SWEEP, "next_sweep": NEXT_SWEEP})
            return self.send_json(200, data)
        q = parse_qs(u.query)
        if u.path == "/api/jobs":
            return self.send_json(200, {"ok": True, "jobs": [
                row for row in (job_view(j) for j in list(JOBS)) if row]})
        if u.path == "/api/job":
            data = job_view(q.get("id", [""])[0])
            return self.send_json(200 if data else 404, data or {"ok": False, "error": "job not found"})
        slug = q.get("slug", [""])[0]
        item = find_item(slug)
        if u.path == "/api/source":
            name = q.get("name", [""])[0]
            safe = bool(name) and "\\" not in name and ".." not in name \
                and Path(name).name == name
            if not item or not safe:
                return self.send_json(404, {"ok": False, "error": "source not found"})
            path = None
            if name == "transcript":
                path = item / "transcript.md"
            else:
                for entry in V.load_status(item).get("input_files") or []:
                    if entry.get("name") == name and entry.get("converted"):
                        candidate = Path(entry["converted"])
                        if not candidate.is_absolute():
                            candidate = item / candidate
                        if candidate.is_file():
                            path = candidate
                if path is None:
                    for entry in D.list_documents():
                        if entry.get("name") == name and entry.get("owner") == item.name:
                            path = document_text_path(entry)
                if path is None:
                    for folder in ("inputs", "attachments"):
                        candidate = item / folder / name
                        if candidate.is_file() and candidate.suffix.lower() in (".md", ".txt"):
                            path = candidate
            if not path or not path.is_file():
                return self.send_json(404, {"ok": False, "error": "source not found"})
            return self.send_json(200, {"ok": True, "name": name,
                                        "text": path.read_text(
                                            encoding="utf-8", errors="replace")[:500000]})
        if u.path == "/api/item":
            if not item:
                return self.send_json(404, {"ok": False, "error": "item not found"})
            st = V.load_status(item)
            instruction_path = item / "instruction.txt"
            instruction = instruction_path.read_text(encoding="utf-8") if instruction_path.is_file() else ""
            if RS.enabled():
                return self.send_json(200, RS.item_info(LIB, APP / "data", RS.db_path(), slug))
            return self.send_json(200, {"ok": True, "slug": slug, "files": item_files(item),
                                        "instruction": instruction,
                                        "state": V.effective_state(st), "stage": st.get("stage"),
                                        "workflow": st.get("workflow"), "url": st.get("url"),
                                        "prompt": st.get("prompt"), "error": st.get("error"),
                                        "warnings": st.get("warnings") or [],
                                        "output_type": st.get("output_type", "prompt"),
                                        "output_file": st.get("output_file", "PROMPT.md"),
                                        "duplicate": st.get("duplicate"), "retryable": st.get("retryable", False)})
        if u.path in ("/api/transcript", "/api/output"):
            run_id = q.get("run", [""])[0] if u.path == "/api/output" else ""
            if run_id and RS.enabled() and slug:
                text = RS.version_output_text(LIB, RS.db_path(), slug, run_id)
                if text is None:
                    return self.send_json(404, {"ok": False, "error": "version not found"})
                return self.send_json(200, {"ok": True, "text": text})
            if u.path == "/api/output":
                if RS.enabled() and slug:
                    info = RS.item_info(LIB, APP / "data", RS.db_path(), slug)
                    output_file = info.get("output_file", "PROMPT.md")
                else:
                    output_file = V.load_status(item).get("output_file", "PROMPT.md") if item else ""
                name = output_file if output_file in OUTPUT_FILES else ""
            else:
                name = "transcript.md"
            if RS.enabled() and slug and name:
                text = RS.output_text(LIB, RS.db_path(), slug, name)
                if text is None:
                    return self.send_json(404, {"ok": False, "error": "not found"})
                return self.send_json(200, {"ok": True, "text": text})
            path = item / name if item else None
            if not path or not name or not path.is_file():
                return self.send_json(404, {"ok": False, "error": "not found"})
            return self.send_json(200, {"ok": True, "text": path.read_text(encoding="utf-8")[:500000]})
        if u.path == "/api/file":
            rel = q.get("path", [""])[0]
            allowed = rel in (*OUTPUT_FILES, "transcript.md", "BLUEPRINT.md") or (
                "/" in rel and rel.split("/")[0] in ("inputs", "attachments"))
            if RS.enabled():
                path = RS.file_path(LIB, RS.db_path(), slug, rel) if slug and allowed else None
            else:
                path = item_file_path(item, rel) if item and allowed else None
            if not path:
                return self.send_json(404, {"ok": False, "error": "file not found"})
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
            if parse_qs(u.query).get("download", [""])[0] in ("1", "true", "yes"):
                safe = path.name.replace('"', "").replace("\r", "").replace("\n", "")
                self.send_header("Content-Disposition", f'attachment; filename="{safe}"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_json(404, {"ok": False, "error": "unknown route"})

    @guarded
    def do_DELETE(self):
        u = urlparse(self.path)
        if u.path.startswith("/api/groups/"):
            group_id = unquote(u.path[len("/api/groups/"):]).strip()
            if not group_id:
                return self.send_json(400, {"ok": False, "error": "group id is required"})
            if not G.find(group_id):
                return self.send_json(404, {"ok": False, "error": "group not found"})
            return self.send_json(200, {"ok": True, "group": G.remove(group_id)})
        return self.send_json(404, {"ok": False, "error": "unknown route"})

    @guarded
    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/api/groups":
            body = self.body_json()
            name = str(body.get("name") or "").strip()
            if not name:
                return self.send_json(400, {"ok": False, "error": "group name is required"})
            group = G.ensure(name, str(body.get("kind") or "documents"))
            return self.send_json(200, {"ok": True, "group": group})
        if u.path == "/api/rename":
            body = self.body_json()
            kind = str(body.get("kind") or "")
            ident = str(body.get("id") or "").strip()
            title = str(body.get("title") or "").strip()
            if not ident or not title:
                return self.send_json(400, {"ok": False,
                                            "error": "id and title are required"})
            if kind == "document":
                row = D.rename(ident, title)
            elif kind == "group":
                existing = G.find(ident)
                before = existing["name"] if existing else ident
                if existing:
                    row = G.rename(existing["id"], title)
                else:
                    # Legacy topics may exist only in items/documents: rename members,
                    # but do not invent a stray group record.
                    row = {"id": ident, "name": title}
                if before and before != title:
                    # Group identity is a string used by both stores: rename all members.
                    data = D.load_registry()
                    changed = False
                    for entry in data.get("documents", []):
                        if entry.get("topic") == before:
                            entry["topic"] = title
                            changed = True
                    if changed:
                        D.save_registry(data)
                    for child in sorted(LIB.iterdir()):
                        candidates = [child] + ([p for p in child.iterdir() if p.is_dir()]
                                                if child.is_dir() else [])
                        for candidate in candidates:
                            st = V.load_status(candidate)
                            if st.get("group") == before:
                                V.set_state(candidate, st.get("state", "queued"), group=title)
            elif kind == "playlist":
                row = None
                parent = find_item(ident)
                if parent and (parent / "playlist.json").is_file():
                    data = json.loads((parent / "playlist.json").read_text(encoding="utf-8"))
                    data["title"] = title[:200]
                    V.atomic_json_write(parent / "playlist.json", data)
                    row = {"slug": ident, "title": title}
            else:
                row = None
                item = find_item(ident)
                if item:
                    V.set_state(item, V.load_status(item).get("state", "queued"),
                                title=title[:200], custom_title=True)
                    row = {"slug": ident, "title": title}
            if not row:
                return self.send_json(404, {"ok": False, "error": "target not found"})
            return self.send_json(200, {"ok": True, "kind": kind, "item": row})
        if u.path == "/api/run":
            ctype = self.headers.get("Content-Type", "")
            if "multipart/form-data" in ctype:
                try:
                    fields, files = self.parse_multipart()
                except Exception as exc:
                    return self.send_json(400, {"ok": False, "error": str(exc)})
            else:
                fields, files = self.body_json(), []
            upload_error = validate_upload_files(files)
            if upload_error:
                return self.send_json(400, {"ok": False, "error": upload_error})
            if u.path == "/api/run":
                output_type = str(fields.get("output_type") or "auto").strip().lower()
                if output_type not in OUTPUT_TYPES:
                    return self.send_json(400, {"ok": False, "error": "unsupported output type"})
                fields["output_type"] = output_type
            res = start_job(fields, files)
            if res.get("ok") and files:
                res["uploaded"] = [{"name": n, "bytes": len(b)} for n, b in files]
            return self.send_json(200 if res.get("ok") else 400, res)
        if u.path == "/api/job/stop":
            body = self.body_json()
            return self.send_json(200, stop_job(str(body.get("id") or body.get("job") or "")))
        if u.path == "/api/retry":
            body = self.body_json()
            slug = str(body.get("slug") or "")
            fields = retry_fields(slug)
            if not fields:
                return self.send_json(404, {"ok": False, "error": "item has no stored instruction/URL"})
            fields["step"] = body.get("step") or fields.get("step") or "all"
            res = start_job(fields, slug=slug, force=False)
            return self.send_json(200 if res.get("ok") else 400, res)
        if u.path == "/api/rerun":
            body = self.body_json()
            slugs = body.get("batch") or [body.get("slug")]
            step = str(body.get("step", "all"))
            has_override = "instruction" in body or "intention" in body
            override = body.get("instruction", body.get("intention"))
            if has_override and not str(override or "").strip():
                return self.send_json(400, {"ok": False, "error": "instruction cannot be empty"})
            results = []
            for slug in slugs:
                fields = retry_fields(str(slug))
                if not fields:
                    results.append({"slug": slug, "ok": False, "error": "not found"})
                    continue
                fields["step"] = step
                if has_override:
                    item = find_item(str(slug))
                    if not item:
                        results.append({"slug": slug, "ok": False, "error": "item not found"})
                        continue
                    instruction = str(override)
                    V.backup_before_overwrite(item / "instruction.txt")
                    try:
                        (item / "instruction.txt").write_text(instruction, encoding="utf-8")
                    except OSError as exc:
                        results.append({"slug": slug, "ok": False, "error": f"could not save instruction: {exc}"})
                        continue
                    fields["instruction"] = instruction
                    fields["instructions"] = instruction
                results.append(start_job(fields, slug=str(slug), force=bool(body.get("force"))))
            return self.send_json(200, {"ok": any(r.get("ok") for r in results), "jobs": results})
        if u.path == "/api/duplicate":
            body = self.body_json()
            url = str(body.get("url") or "")
            hashes = [str(h) for h in body.get("hashes", [])]
            hit_url = bool(url and find_item_by_url(url))
            docs = [d for h in hashes for d in D.list_documents() if d.get("sha256") == h]
            bundle = U.find_duplicate(LIB, hashes)
            return self.send_json(200, {"ok": True, "duplicate_url": hit_url,
                                        "documents": docs, "bundle": bundle})
        if u.path == "/api/trash/purge":
            body = self.body_json()
            dry = bool(body.get("dry_run"))
            if not dry and not body.get("confirm"):
                return self.send_json(400, {"ok": False,
                                            "error": "confirm: true is required"})
            global LAST_SWEEP, NEXT_SWEEP
            paths = [str(p) for p in body.get("paths") or [] if str(p).strip()]
            rows = T.purge_paths(paths, dry_run=dry) if paths else T.sweep(dry_run=dry)
            LAST_SWEEP = time.time()
            NEXT_SWEEP = time.time() + max(60, T.settings()["interval_min"] * 60)
            publish("trash", {"changed": True, "count": len(rows)})
            return self.send_json(200, {"ok": True, "dry_run": dry,
                                        "count": len(rows), "removed": rows})
        if u.path == "/api/remove":
            body = self.body_json()
            slug = str(body.get("slug") or "")
            with JLOCK:
                busy = any(j.get("slug") == slug and j.get("state") == "running"
                           for j in JOBS.values())
            if busy:
                return self.send_json(409, {"ok": False, "error": "a run is still active for this item"})
            item = find_item(slug)
            if not item:
                return self.send_json(404, {"ok": False, "error": "item not found"})
            stamp = time.strftime("%Y%m%d-%H%M%S")
            dest = APP / "trash" / f"{stamp}-{item.name}"
            shutil.move(str(item), str(dest))
            if RS.enabled():
                import store_write
                store_write.soft_delete(item)
            # Stamp the entry time so the purge grace period starts now, not at the
            # source file's original mtime.
            try:
                os.utime(dest)
            except OSError:
                pass
            for d in D.list_documents():
                if d.get("owner") == slug:
                    D.mark_removed(d["id"])
            V.record(slug, removed=True)
            publish("library", {"changed": True, "slug": slug})
            return self.send_json(200, {"ok": True, "slug": slug, "moved_to": str(dest.relative_to(APP))})
        self.send_json(404, {"ok": False, "error": "unknown route"})


def trash_sweep_loop():
    """Background purge sweep. Errors are contained so the app never fails to boot."""
    global LAST_SWEEP, NEXT_SWEEP
    while True:
        cfg = T.settings()
        interval = max(60, cfg["interval_min"] * 60)
        if cfg["enabled"]:
            try:
                T.sweep(dry_run=cfg["dry_run"])
            except Exception as exc:  # noqa: BLE001 - never kill the app
                print(f"[v2s] trash sweep failed: {exc}", flush=True)
            LAST_SWEEP = time.time()
        NEXT_SWEEP = time.time() + interval
        time.sleep(interval)


def start_trash_sweep():
    if not T.settings()["enabled"]:
        return
    threading.Thread(target=trash_sweep_loop, daemon=True).start()


if __name__ == "__main__":
    if not (SCRIPTS / "pipeline.py").is_file():
        sys.exit("ERROR: scripts/pipeline.py missing")
    if RS.enabled():
        # Create/upgrade the schema before the first request touches it.
        import store
        s = store.Store(RS.db_path())
        try:
            s.initialize()
        finally:
            s.close()
    start_trash_sweep()
    print(f"video2solution → http://127.0.0.1:{PORT}  (Ctrl+C to stop)", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
