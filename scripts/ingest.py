#!/usr/bin/env python3
"""video2solution — ingest engine. ONE transcript per item, engine ladder.

Ladder (Blueprint.md §3.5):
  1. English captions (manual > auto)      — free
  2. native-language captions (decent)     — free, then translated to English
  3. Groq whisper-large-v3-turbo            — original language; whisper-large-v3 for translations
  4. voxtype offline                       — English ONLY; non-English offline = flagged failure

English by default: a non-English transcript is translated to English. Captions are
translated as text (cheap, no audio re-download); audio falls back to Groq's
translations endpoint. Set V2S_ENGLISH_TRANSCRIPT=false (or pass --no-english) to
keep the source language instead. A translation failure never mislabels the item:
the original language is kept and the error is recorded in status.json.

Stdlib only. Key: $GROQ_API_KEY from the app's own .env (loaded by vslib).
Usage: ingest.py URL [--library P] [--engine auto|captions|groq|groq-translate|local]
                   [--instructions TXT] [--force] [--enum-only] [--attach FILE ...]
Prints one JSON result on stdout.
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vslib as V
import ai_client

GROQ_BASE = "https://api.groq.com/openai/v1/audio"
GROQ_TRANSCRIPTION_MODEL = os.environ.get(
    "V2S_GROQ_TRANSCRIPTION_MODEL", "whisper-large-v3-turbo")
GROQ_TRANSLATION_MODEL = os.environ.get(
    "V2S_GROQ_TRANSLATION_MODEL", "whisper-large-v3")
LANG_MAP = {"english": "en", "urdu": "ur", "hindi": "hi", "arabic": "ar", "spanish": "es",
            "french": "fr", "german": "de", "portuguese": "pt", "russian": "ru", "chinese": "zh",
            "japanese": "ja", "korean": "ko", "turkish": "tr", "italian": "it", "dutch": "nl",
            "polish": "pl", "indonesian": "id", "vietnamese": "vi", "thai": "th", "persian": "fa",
            "bengali": "bn", "tamil": "ta", "telugu": "te", "marathi": "mr", "punjabi": "pa"}
MAX_CHUNK_BYTES = 24 * 1024 * 1024       # stay under the 25MB free-tier cap
MIN_GROQ_GAP = max(0.0, float(os.environ.get("V2S_GROQ_MIN_GAP", "3.5")))
_GROQ_LOCK = threading.Lock()
_LAST_GROQ = [0.0]
ATTACH_MAX_FILES = 20
ATTACH_MAX_BYTES = 50 * 1024 * 1024
TRANS_CHUNK = 8000                          # upper character cap; token budget may split earlier
TRANS_MAX_CHARS = 60000                     # past this, keep the source language + say so
TRANS_GAP = max(0.0, float(os.environ.get("V2S_TRANSLATION_GAP", "1.0")))


class IngestError(Exception):
    def __init__(self, reason, retryable=False):
        super().__init__(reason)
        self.reason = reason
        self.retryable = retryable


def run(cmd, timeout=120):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def log(msg):
    print(f"[ingest] {msg}", file=sys.stderr)


def progress(msg):
    print(f"[progress] {msg}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- meta / playlist

def yt_meta(url):
    rc, out, err = run(["yt-dlp", "-J", "--skip-download", "--no-warnings", "--no-playlist", url], timeout=90)
    if rc != 0 or not out.strip():
        raise IngestError(f"metadata fetch failed: {err.strip()[-300:]}", retryable=True)
    return json.loads(out)


def yt_playlist(url):
    rc, out, err = run(["yt-dlp", "-J", "--flat-playlist", "--no-warnings", url], timeout=120)
    if rc != 0 or not out.strip():
        raise IngestError(f"playlist fetch failed: {err.strip()[-300:]}", retryable=True)
    return json.loads(out)


def is_playlist_url(url):
    return ("list=" in url and "watch?v=" not in url) or "/playlist" in url


# ---------------------------------------------------------------- captions

def fetch_vtt(url, tmp, langs, auto):
    flag = "--write-auto-subs" if auto else "--write-subs"
    prefix = f"subs_{uuid.uuid4().hex}_"
    rc, out, err = run([
        "yt-dlp", "--skip-download", "--no-warnings", "--no-playlist",
        flag, "--sub-langs", langs, "--sub-format", "vtt/best", "--convert-subs", "vtt",
        "-o", str(tmp / f"{prefix}%(id)s.%(ext)s"), url], timeout=120)
    vtts = sorted(tmp.glob(f"{prefix}*.vtt"))
    return vtts[0] if vtts else None


def vtt_to_lines(vtt_path):
    """VTT -> [(seconds, text)] with rolling-duplicate dedupe and tag stripping."""
    raw = Path(vtt_path).read_text(encoding="utf-8", errors="replace")
    lines = []
    last_text = None
    ts = None
    for line in raw.splitlines():
        line = line.strip()
        m = re.match(r"(\d{2}):(\d{2}):(\d{2})[.,]\d{3}\s*-->", line)
        if m:
            h, mi, s = map(int, m.groups())
            ts = h * 3600 + mi * 60 + s
            continue
        if not line or line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")) or "-->" in line:
            continue
        if re.fullmatch(r"\d+", line):
            continue
        text = re.sub(r"<[^>]+>", "", line).strip()
        text = re.sub(r"\s+", " ", text)
        if not text or ts is None:
            continue
        if text == last_text:          # YouTube auto-caption rolling repeats
            continue
        lines.append((ts, text))
        last_text = text
    return lines


def fmt_ts(sec):
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def lines_to_md(lines):
    return "\n".join(f"[{fmt_ts(t)}] {txt}" for t, txt in lines)


def quality_gate(lines):
    """Non-empty, not repeating garbage. Returns (ok, reason)."""
    if not lines:
        return False, "empty transcript"
    texts = [t for _, t in lines]
    total_chars = sum(len(t) for t in texts)
    if total_chars < 80:
        return False, f"too short ({total_chars} chars)"
    uniq = len(set(texts)) / len(texts)
    if uniq < 0.30:
        return False, f"repeating garbage (unique ratio {uniq:.2f})"
    run_len = best = 1
    for a, b in zip(texts, texts[1:]):
        run_len = run_len + 1 if a == b else 1
        best = max(best, run_len)
    if best > 3:
        return False, f"identical line repeated {best}x"
    return True, "ok"


def captions_path(url, meta, tmp):
    """Ladder steps 1-2. Returns (lines, lang, kind) or (None, None, None)."""
    manual = meta.get("subtitles")
    automatic = meta.get("automatic_captions")
    candidates = None
    if isinstance(manual, dict) and isinstance(automatic, dict):
        manual_en = [code for code in manual if code.lower() in ("en", "en-us", "en-gb")]
        automatic_en = [code for code in automatic
                        if code.lower() in ("en", "en-us", "en-gb", "en-orig")]
        candidates = []
        if manual_en:
            candidates.append((",".join(manual_en), False, "en", "captions-manual-en"))
        if automatic_en:
            candidates.append((",".join(automatic_en), True, "en", "captions-auto-en"))

    lang = (meta.get("language") or meta.get("default_audio_language") or "").split("-")[0]
    if lang and lang != "en":
        if candidates is None:
            candidates = [
                ("en,en-US,en-GB", False, "en", "captions-manual-en"),
                ("en,en-US,en-GB,en-orig", True, "en", "captions-auto-en"),
            ]
        native_codes = [
            code for code in automatic
            if code.lower() == lang or code.lower().startswith(lang + "-")
        ] if isinstance(automatic, dict) else []
        if candidates is not None and (not isinstance(manual, dict) or not isinstance(automatic, dict)):
            candidates.append((f"{lang}.*,{lang}", True, lang, "captions-native"))
        elif native_codes:
            candidates.append((",".join(native_codes), True, lang, "captions-native"))
    elif candidates is None:
        candidates = [
            ("en,en-US,en-GB", False, "en", "captions-manual-en"),
            ("en,en-US,en-GB,en-orig", True, "en", "captions-auto-en"),
        ]

    for langs, auto, result_lang, kind in candidates:
        progress(f"Checking {result_lang} {'automatic' if auto else 'manual'} captions")
        started = time.perf_counter()
        vtt = fetch_vtt(url, tmp, langs, auto=auto)
        progress(f"Caption probe finished in {time.perf_counter() - started:.1f}s")
        if not vtt:
            continue
        lines = vtt_to_lines(vtt)
        ok, why = quality_gate(lines)
        if ok:
            return lines, result_lang, kind
        log(f"{kind} failed gate: {why}")
    return None, None, None


# ---------------------------------------------------------------- english

def english_enabled():
    """Deliverables and transcripts are English unless explicitly opted out."""
    return str(os.environ.get("V2S_ENGLISH_TRANSCRIPT", "true")).strip().lower() in \
        ("1", "true", "on", "yes")


_TRANSLATION_SYSTEM = (
    "You translate text into natural, fluent English. Keep every [[n]] marker "
    "exactly where it appears. Do not add commentary, headings or explanations. "
    "Output only the translation.")


def _translation_token_limits(text):
    input_tokens = ai_client._est_tokens(text, _TRANSLATION_SYSTEM)
    max_tokens = min(4096, max(1, math.ceil(input_tokens * 1.2)))
    return input_tokens, max_tokens


def _ai_translate(text):
    _, max_tokens = _translation_token_limits(text)
    try:
        return ai_client.complete(text, system=_TRANSLATION_SYSTEM, max_tokens=max_tokens)
    except ai_client.AIError as exc:
        raise IngestError(f"translation failed: {exc.reason}", retryable=exc.retryable)
    except Exception as exc:
        raise IngestError(f"translation failed: {exc}", retryable=True)


def translate_lines(lines, src_lang, engine_prefix="captions"):
    """Translate [(offset, text), ...] to English, keeping offsets and line count.

    Lines are numbered [[0]], [[1]] ... before the call and matched back afterwards,
    so a model that reflows a paragraph cannot shift timestamps onto other text.
    """
    total = sum(len(t) for _, t in lines)
    if total > TRANS_MAX_CHARS:
        raise IngestError(
            f"translation skipped: {total} chars exceeds the {TRANS_MAX_CHARS} cap",
            retryable=False)
    chunks, cur, n = [], [], 0
    for i, (off, t) in enumerate(lines):
        row = (i, off, t)
        candidate = cur + [row]
        marked = "\n".join(f"[[{idx}]]{line}" for idx, _, line in candidate)
        input_tokens, max_tokens = _translation_token_limits(marked)
        too_large = input_tokens + max_tokens > ai_client.TPM_BUDGET
        over_chunk = n + len(t) + 1 > TRANS_CHUNK
        if cur and (too_large or over_chunk):
            chunks.append(cur)
            cur, n = [row], len(t) + 1
            marked = f"[[{i}]]{t}"
            input_tokens, max_tokens = _translation_token_limits(marked)
            too_large = input_tokens + max_tokens > ai_client.TPM_BUDGET
        else:
            cur, n = candidate, n + len(t) + 1
        if too_large:
            raise IngestError(
                f"translation chunk estimate ({input_tokens + max_tokens} tokens) exceeds "
                f"configured TPM_BUDGET ({ai_client.TPM_BUDGET}); reduce the input or "
                "adjust the account-specific budget",
                retryable=False)
    if cur:
        chunks.append(cur)
    out = []
    for ci, ch in enumerate(chunks):
        marked = "\n".join(f"[[{i}]]{t}" for i, _, t in ch)
        started = time.perf_counter()
        eng = _ai_translate(marked)
        progress(f"Translation chunk {ci + 1}/{len(chunks)} returned in {time.perf_counter() - started:.1f}s")
        pieces = {}
        for m in re.finditer(r"\[\[(\d+)\]\]\s*(.*?)(?=\[\[\d+\]\]|\Z)", eng, re.S):
            pieces[int(m.group(1))] = m.group(2).strip()
        missing = [i for i, _, _ in ch if not pieces.get(i)]
        if missing:
            raise IngestError(
                f"translation lost {len(missing)} of {len(ch)} lines", retryable=True)
        for i, off, _ in ch:
            out.append((off, pieces[i]))
        if ci < len(chunks) - 1:
            time.sleep(TRANS_GAP)                   # stay inside the free-tier RPM budget
    ok, why = quality_gate(out)
    if not ok:
        raise IngestError(f"translated transcript failed gate: {why}", retryable=True)
    return out, "en", engine_prefix + "-translated"


def auto_ladder(meta, want_english=True):
    """Pick the `auto` engine ladder, honouring the English-output policy.

    A non-English video never reaches the original-language audio engine:
    groq-translate returns English directly, and native captions are translated
    as text, which is far cheaper than re-downloading audio.
    """
    src = (meta.get("language") or meta.get("default_audio_language") or "en").split("-")[0]
    if want_english and src != "en":
        return ["captions", "groq-translate", "local"]
    return ["captions", "groq", "local"]


# ---------------------------------------------------------------- Groq

def groq_key():
    k = os.environ.get("GROQ_API_KEY", "").strip()
    if not k:
        raise IngestError("no Groq key (set GROQ_API_KEY in the app's own .env)")
    return k


def download_audio(url, tmp):
    progress("Downloading source audio")
    started = time.perf_counter()
    rc, out, err = run([
        "yt-dlp", "--no-playlist", "--no-warnings", "--concurrent-fragments", "4",
        "-f", "bestaudio[ext=m4a]/bestaudio/best",
        "-o", str(tmp / "src.%(ext)s"), url], timeout=600)
    srcs = [p for p in tmp.glob("src.*")]
    if rc != 0 or not srcs:
        raise IngestError(f"audio download failed: {err.strip()[-300:]}", retryable=True)
    progress(f"Audio download finished in {time.perf_counter() - started:.1f}s")
    small = tmp / "audio16k.m4a"
    progress("Preparing audio for transcription")
    started = time.perf_counter()
    rc, out, err = run(["ffmpeg", "-y", "-i", str(srcs[0]), "-ar", "16000", "-ac", "1",
                        "-c:a", "aac", "-b:a", "32k", str(small)], timeout=300)
    if rc != 0 or not small.exists():
        raise IngestError(f"audio convert failed: {err.strip()[-200:]}")
    progress(f"Audio preparation finished in {time.perf_counter() - started:.1f}s")
    return small


def split_chunks(audio, tmp):
    if audio.stat().st_size <= MAX_CHUNK_BYTES:
        return [(audio, 0.0)]
    rc, out, err = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "json", str(audio)], timeout=60)
    dur = float(json.loads(out)["format"]["duration"])
    seg_time = max(60, int(dur * MAX_CHUNK_BYTES / audio.stat().st_size))
    rc, out, err = run(["ffmpeg", "-y", "-i", str(audio), "-f", "segment",
                        "-segment_time", str(seg_time), "-c", "copy",
                        str(tmp / "chunk_%03d.m4a")], timeout=300)
    chunks = sorted(tmp.glob("chunk_*.m4a"))
    if not chunks:
        raise IngestError("audio chunking failed")
    return [(c, i * seg_time) for i, c in enumerate(chunks)]


def groq_post(endpoint, audio_path, key):
    with _GROQ_LOCK:
        gap = time.monotonic() - _LAST_GROQ[0]
        if gap < MIN_GROQ_GAP:
            time.sleep(MIN_GROQ_GAP - gap)
        _LAST_GROQ[0] = time.monotonic()
    boundary = uuid.uuid4().hex
    model = GROQ_TRANSLATION_MODEL if endpoint == "translations" else GROQ_TRANSCRIPTION_MODEL
    fields = [("model", model), ("response_format", "verbose_json"),
              ("timestamp_granularities[]", "segment")]
    body = b""
    for name, val in fields:
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{val}\r\n").encode()
    fname = audio_path.name
    body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{fname}\"\r\n"
             f"Content-Type: application/octet-stream\r\n\r\n").encode()
    body += audio_path.read_bytes() + b"\r\n"
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        f"{GROQ_BASE}/{endpoint}", data=body,
        headers={"Authorization": f"Bearer {key}",
                 "User-Agent": "video2solution/1.0",   # Cloudflare 1010 blocks Python-urllib default UA
                 "Accept": "application/json",
                 "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:200]
        e.close()
        if e.code == 429:
            retry_after = e.headers.get("Retry-After") if e.headers else None
            hint = f"; Retry-After: {retry_after}" if retry_after else ""
            raise IngestError(f"Groq rate limit (429){hint}: {detail}", retryable=True)
        if e.code in (401, 403):
            raise IngestError(f"Groq auth failed ({e.code}) — check the key")
        raise IngestError(f"Groq HTTP {e.code}: {detail}", retryable=e.code >= 500)
    except (urllib.error.URLError, TimeoutError) as e:
        raise IngestError(f"Groq network error: {e}", retryable=True)


def groq_path(url, tmp, translate=False):
    key = groq_key()
    audio = download_audio(url, tmp)
    chunks = split_chunks(audio, tmp)
    endpoint = "translations" if translate else "transcriptions"
    lines, lang = [], None
    for i, (chunk, offset) in enumerate(chunks):
        progress(f"Sending audio chunk {i + 1}/{len(chunks)} for {endpoint}")
        started = time.perf_counter()
        res = groq_post(endpoint, chunk, key)
        progress(f"Audio chunk {i + 1}/{len(chunks)} returned in {time.perf_counter() - started:.1f}s")
        lang = lang or res.get("language")
        for seg in res.get("segments", []):
            text = re.sub(r"\s+", " ", (seg.get("text") or "").strip())
            if text:
                lines.append((offset + float(seg.get("start", 0)), text))
        if not res.get("segments") and res.get("text"):
            lines.append((offset, res["text"].strip()))
    ok, why = quality_gate(lines)
    if not ok:
        raise IngestError(f"Groq transcript failed quality gate: {why}", retryable=True)
    if translate:
        lang = "en"
    lang = LANG_MAP.get((lang or "").lower(), (lang or "unknown").lower())
    return lines, lang, ("groq-translate" if translate else "groq")


# ---------------------------------------------------------------- voxtype (offline)

def voxtype_path(url, meta, tmp):
    lang = (meta.get("language") or meta.get("default_audio_language") or "en").split("-")[0]
    if lang and lang != "en":
        raise IngestError(f"offline-english-only: video language '{lang}' needs Groq or captions")
    audio = download_audio(url, tmp)
    wav = tmp / "audio16k.wav"
    rc, out, err = run(["ffmpeg", "-y", "-i", str(audio), "-ar", "16000", "-ac", "1", str(wav)], timeout=300)
    if rc != 0:
        raise IngestError("wav convert for voxtype failed")
    rc, out, err = run(["voxtype", "transcribe", str(wav)], timeout=900)
    text = out.strip()
    if rc != 0 or not text:
        raise IngestError(f"voxtype failed: {err.strip()[-200:]}", retryable=True)
    lines = [(0, re.sub(r"\s+", " ", text))]
    ok, why = quality_gate(lines)
    if not ok:
        raise IngestError(f"voxtype output failed gate: {why}", retryable=True)
    return lines, "en", "local-voxtype"


# ---------------------------------------------------------------- item writing

def write_transcript(item, lines, meta, engine, lang, url, translated_from=None):
    fm = {"video_id": meta.get("id"), "title": meta.get("title"), "language": lang,
          "engine": engine, "source_url": url, "ingested_at": V.now_iso()}
    if translated_from:
        fm["translated_from"] = translated_from
    body = "---\n" + "\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fm.items())
    body += "\n---\n\n" + lines_to_md(lines) + "\n"
    V.atomic_write_text(item / "transcript.md", body)


def attachment_markdown(path: Path, item: Path):
    """Convert one uploaded file to Markdown via the local MarkItDown CLI.

    Free, local, no daemon. Returns the converted path, or None when the CLI is
    missing or the file cannot be read. Raw uploads are always kept as well.
    """
    exe = shutil.which("markitdown")
    if not exe:
        return None
    out = item / "inputs" / (path.name + ".md")
    try:
        p = subprocess.run([exe, str(path), "-o", str(out)],
                           capture_output=True, text=True, timeout=180)
        if p.returncode == 0 and out.is_file() and out.stat().st_size > 0:
            return out
    except (OSError, subprocess.TimeoutExpired):
        pass
    if out.exists():
        out.unlink()
    return None


def prune_stale_tmp(max_age_hours=6):
    """Delete orphaned vs-ingest-* working dirs left by interrupted runs.

    They hold ephemeral downloaded audio, never user items, so they are
    deleted (not moved to trash/) — large media must not accumulate on the
    SSD. Removing a library item still goes to trash/.
    """
    root = Path(tempfile.gettempdir())
    cutoff = time.time() - max_age_hours * 3600
    for d in root.glob("vs-ingest-*"):
        try:
            if d.is_dir() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def ingest_single(url, library, engine="auto", instructions="", force=False, attachments=(), meta=None):
    library = Path(library)
    meta = meta or yt_meta(url)
    vid = meta.get("id")
    existing = V.find_by_video_id(library, vid)
    if existing and not force:
        st = V.load_status(existing)
        if st.get("state") in V.DONE_STATES:
            return {"ok": True, "skipped": True, "slug": existing.name, "path": str(existing),
                    "state": st["state"], "reason": "already ingested (idempotent)"}
    slug = f"{V.slugify(meta.get('title') or vid)}-{vid}"
    item = existing or (library / slug)
    item.mkdir(parents=True, exist_ok=True)
    intake = {"url": url, "instructions": instructions, "engine_requested": engine,
              "created": V.now_iso()}
    V.atomic_json_write(item / "intake.json", intake)
    V.atomic_json_write(item / "meta.json", V.trim_meta(meta))
    V.set_state(item, "ingesting", video_id=vid, title=meta.get("title"),
                duration=meta.get("duration"), url=url, thumbnail=meta.get("thumbnail"))
    # attachments: raw copy + local Markdown conversion (Hermes can read the .md)
    if attachments:
        inputs = item / "inputs"
        inputs.mkdir(exist_ok=True)
        total = 0
        manifest = []
        for a in attachments[:ATTACH_MAX_FILES]:
            p = Path(a).expanduser()
            if not p.is_file():
                raise IngestError(f"attachment not found: {a}")
            total += p.stat().st_size
            if total > ATTACH_MAX_BYTES:
                raise IngestError("attachments exceed 50MB cap")
            shutil.copy2(p, inputs / p.name)
            converted = attachment_markdown(p, item)
            manifest.append({"name": p.name, "bytes": p.stat().st_size,
                             "converted": converted.name if converted else None})
        V.atomic_json_write(inputs / "attachments.json", manifest)
    prune_stale_tmp()
    tmp = Path(tempfile.mkdtemp(prefix="vs-ingest-"))
    try:
        lines = lang = kind = None
        translated_from = None
        trans_error = None
        fallback = None          # source-language transcript if English fails
        errors = []
        ladder = []
        want_english = english_enabled()
        if engine == "auto":
            ladder = auto_ladder(meta, want_english)
        elif engine == "captions":
            ladder = ["captions"]
        elif engine == "groq":
            ladder = ["groq"]
        elif engine == "groq-translate":
            ladder = ["groq-translate"]
        elif engine == "local":
            ladder = ["local"]
        for step in ladder:
            try:
                if step == "captions":
                    lines, lang, kind = captions_path(url, meta, tmp)
                    if lines is None:
                        errors.append("captions: none passed quality gate")
                        continue
                    if want_english and lang != "en":
                        src = lang
                        try:
                            lines, lang, kind = translate_lines(lines, src, kind or "captions")
                            translated_from = src
                        except IngestError as e:
                            trans_error = e.reason
                            errors.append(f"translate: {e.reason}")
                            fallback = (list(lines), src, kind or "captions")
                            continue
                elif step in ("groq", "groq-translate"):
                    lines, lang, kind = groq_path(url, tmp, translate=(step == "groq-translate"))
                    if want_english and step == "groq" and lang != "en":
                        src = lang
                        try:
                            lines, lang, kind = translate_lines(lines, src, (kind or "groq") + "-text")
                            translated_from = src
                        except IngestError as e:
                            trans_error = e.reason
                            errors.append(f"translate: {e.reason}")
                            fallback = (list(lines), src, kind or "groq")
                            continue
                elif step == "local":
                    lines, lang, kind = voxtype_path(url, meta, tmp)
                break
            except IngestError as e:
                errors.append(f"{step}: {e.reason}")
                if not e.retryable and step in ("groq", "groq-translate") and "auth" in e.reason:
                    break                      # bad key: local fallback still possible
                continue
        if lines is None and fallback:
            # English was impossible. Keep the source language rather than lose
            # the only transcript this item has.
            lines, lang, kind = fallback
            translated_from = None
        if lines is None:
            V.set_state(item, "failed", error="; ".join(errors), retryable=True)
            return {"ok": False, "slug": item.name, "path": str(item), "state": "failed",
                    "reason": "; ".join(errors)}
        write_transcript(item, lines, meta, kind, lang, url, translated_from=translated_from)
        chars = sum(len(t) for _, t in lines)
        V.set_state(item, "understanding", engine=kind, transcript_lang=lang,
                    transcript_translated_from=translated_from,
                    translation_error=trans_error,
                    transcript_chars=chars, error=None)
        return {"ok": True, "slug": item.name, "path": str(item), "state": "understanding",
                "engine": kind, "transcript_lang": lang,
                "translated_from": translated_from, "translation_error": trans_error,
                "chars": chars}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)   # no .vtt / audio leftovers, ever


def ingest_playlist(url, library, engine="auto", instructions="", enum_only=False, force=False):
    library = Path(library)
    pl = yt_playlist(url)
    entries = pl.get("entries") or []
    if not entries:
        raise IngestError("playlist has no entries")
    slug = f"{V.slugify(pl.get('title') or 'playlist')}-pl-{pl.get('id')}"
    parent = library / slug
    parent.mkdir(parents=True, exist_ok=True)
    children = []
    for e in entries:
        vid = e.get("id")
        curl = e.get("url") or f"https://www.youtube.com/watch?v={vid}"
        if not curl.startswith("http"):
            curl = f"https://www.youtube.com/watch?v={curl}"
        cslug = f"{V.slugify(e.get('title') or vid)}-{vid}"
        cdir = parent / cslug
        cdir.mkdir(exist_ok=True)
        V.atomic_json_write(cdir / "intake.json", {"url": curl, "instructions": instructions,
                                                  "engine_requested": engine, "created": V.now_iso()})
        st = V.load_status(cdir)
        if not st:
            V.set_state(cdir, "queued", video_id=vid, title=e.get("title"),
                        duration=e.get("duration"), url=curl)
        children.append({"video_id": vid, "title": e.get("title"), "url": curl,
                         "slug": cslug, "state": V.load_status(cdir).get("state", "queued")})
    V.atomic_json_write(parent / "playlist.json",
                        {"id": pl.get("id"), "title": pl.get("title"), "url": url,
                         "children": children, "created": V.now_iso()})
    V.rollup_playlist(parent)
    if enum_only:
        return {"ok": True, "playlist": True, "slug": parent.name, "path": str(parent),
                "children": len(children), "enum_only": True}
    results = []
    for ch in children:
        st = V.load_status(parent / ch["slug"])
        if st.get("state") in V.DONE_STATES and not force:
            results.append({"slug": ch["slug"], "skipped": True})
            continue
        try:
            r = ingest_single(ch["url"], library, engine=engine, instructions=instructions, force=force)
            # child lives under parent: move if ingest created it at top level
            top = library / r["slug"]
            target = parent / ch["slug"]
            if top.exists() and top != target:
                if target.exists():
                    shutil.rmtree(target)
                shutil.move(str(top), str(target))
                r["path"] = str(target)
            results.append(r)
        except IngestError as e:
            V.set_state(parent / ch["slug"], "failed", error=e.reason)
            results.append({"slug": ch["slug"], "ok": False, "reason": e.reason})
        V.rollup_playlist(parent)
    return {"ok": True, "playlist": True, "slug": parent.name, "path": str(parent),
            "children": len(children), "results": results}


def main():
    ap = argparse.ArgumentParser(description="video2solution ingest")
    ap.add_argument("url")
    ap.add_argument("--library", default=str(V.DEFAULT_LIBRARY))
    ap.add_argument("--engine", default="auto",
                    choices=["auto", "captions", "groq", "groq-translate", "local"])
    ap.add_argument("--instructions", default="")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--enum-only", action="store_true")
    ap.add_argument("--attach", nargs="*", default=[])
    ap.add_argument("--no-english", dest="no_english", action="store_true",
                    help="keep the source language instead of translating to English")
    args = ap.parse_args()
    if args.no_english:
        os.environ["V2S_ENGLISH_TRANSCRIPT"] = "false"
    library = Path(args.library).expanduser()
    library.mkdir(parents=True, exist_ok=True)
    try:
        if is_playlist_url(args.url):
            res = ingest_playlist(args.url, library, engine=args.engine,
                                  instructions=args.instructions,
                                  enum_only=args.enum_only, force=args.force)
        else:
            if args.enum_only:
                meta = yt_meta(args.url)
                res = {"ok": True, "enum_only": True, "id": meta.get("id"), "title": meta.get("title")}
            else:
                res = ingest_single(args.url, library, engine=args.engine,
                                    instructions=args.instructions, force=args.force,
                                    attachments=args.attach)
    except IngestError as e:
        res = {"ok": False, "reason": e.reason, "retryable": e.retryable}
    except subprocess.TimeoutExpired as e:
        res = {"ok": False, "reason": f"timeout: {e}", "retryable": True}
    print(json.dumps(res, ensure_ascii=False))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
