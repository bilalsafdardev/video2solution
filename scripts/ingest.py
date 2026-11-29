#!/usr/bin/env python3
"""video2solution — ingest engine. ONE transcript per item, engine ladder.

Ladder (Blueprint.md §3.5):
  1. English captions (manual > auto)      — free
  2. native-language captions (decent)     — free, then translated to English
  3. Groq whisper-large-v3-turbo            — original language; whisper-large-v3 for translations
  4. voxtype offline                       — English ONLY; non-English offline = flagged failure

English by default: a non-English transcript is translated to English. Captions are
translated as text (cheap, no audio re-download); audio falls back to Groq's
translations endpoint. English is mandatory: if translation and fallback engines
cannot produce an English transcript, ingestion fails without saving source-language
text.

Stdlib only. Key: $GROQ_API_KEY from the app's own .env (loaded by vslib).
Usage: ingest.py URL [--library P] [--engine auto|captions|groq|groq-translate|local]
                   [--instructions TXT] [--force] [--enum-only] [--attach FILE ...]
Prints one JSON result on stdout.
"""
import argparse
import hashlib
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
import rate_limit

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
# Groq documents 25,000,000 bytes on the free tier. 24 MiB is 25,165,824 bytes,
# so it can exceed the decimal cap; 23 MiB (24,117,248) stays safely below it.
MAX_CHUNK_BYTES = 23 * 1024 * 1024
MIN_GROQ_GAP = max(0.0, float(os.environ.get("V2S_GROQ_MIN_GAP", "3.5")))
_GROQ_LOCK = threading.Lock()
_LAST_GROQ = [0.0]
ATTACH_MAX_FILES = 20
ATTACH_MAX_BYTES = 50 * 1024 * 1024
TRANS_CHUNK = 8000                          # upper character cap; token budget may split earlier
TRANS_DIR = "translations"                 # per-item resume progress for long translations
TRANS_GAP = max(0.0, float(os.environ.get("V2S_TRANSLATION_GAP", "1.0")))


class IngestError(Exception):
    def __init__(self, reason, retryable=False):
        super().__init__(reason)
        self.reason = reason
        self.retryable = retryable


def normalize_lang(value):
    code = str(value or "").strip().lower().split("-")[0]
    return LANG_MAP.get(code, code)


def _stage_for(cmd):
    parts = [str(x) for x in (cmd or [])]
    exe = Path(parts[0]).name if parts else "command"
    if exe.startswith("yt-dlp"):
        if "--flat-playlist" in parts:
            return "playlist enumeration"
        if "--write-subs" in parts or "--write-auto-subs" in parts:
            return "caption download"
        if "-J" in parts:
            return "metadata fetch"
        return "audio download"
    if exe.startswith("ffprobe"):
        return "audio probe"
    if exe.startswith("ffmpeg"):
        return "audio conversion"
    if exe.startswith("voxtype"):
        return "offline transcription"
    if exe.startswith("markitdown"):
        return "document conversion"
    return exe


def run(cmd, timeout=120):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise IngestError(
            f"{_stage_for(cmd)} timed out after {timeout}s", retryable=True) from exc
    return p.returncode, p.stdout, p.stderr


def log(msg):
    print(f"[ingest] {msg}", file=sys.stderr)


def progress(msg):
    print(f"[progress] {msg}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- meta / playlist

def yt_meta(url):
    rc, out, err = run(["yt-dlp", "-J", "--skip-download", "--no-warnings", "--no-playlist", "--", url], timeout=90)
    if rc != 0 or not out.strip():
        raise IngestError(f"metadata fetch failed: {err.strip()[-300:]}", retryable=True)
    return json.loads(out)


def yt_playlist(url):
    rc, out, err = run(["yt-dlp", "-J", "--flat-playlist", "--no-warnings", "--", url], timeout=120)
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
        "-o", str(tmp / f"{prefix}%(id)s.%(ext)s"), "--", url], timeout=120)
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

    lang = normalize_lang(meta.get("language") or meta.get("default_audio_language"))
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


def _translation_units(lines):
    """Split oversized source lines on word boundaries so any line can be chunked."""
    units = []
    for off, text in lines:
        text = str(text or "")
        if len(text) <= TRANS_CHUNK:
            units.append((off, text))
            continue
        buf = ""
        for word in text.split():
            if buf and len(buf) + len(word) + 1 > TRANS_CHUNK:
                units.append((off, buf))
                buf = word
            else:
                buf = f"{buf} {word}".strip()
        if buf:
            units.append((off, buf))
    return units


def _translation_chunks(units):
    """Group units into calls that fit the account's token budget."""
    chunks, cur, n = [], [], 0
    for i, (off, text) in enumerate(units):
        row = (i, off, text)
        candidate = cur + [row]
        marked = "\n".join(f"[[{idx}]]{t}" for idx, _, t in candidate)
        inp, reserve = _translation_token_limits(marked)
        too_large = inp + reserve > ai_client.TPM_BUDGET
        over_chunk = n + len(text) + 1 > TRANS_CHUNK
        if cur and (too_large or over_chunk):
            chunks.append(cur)
            cur, n = [row], len(text) + 1
        else:
            cur, n = candidate, n + len(text) + 1
        marked = "\n".join(f"[[{idx}]]{t}" for idx, _, t in cur)
        inp, reserve = _translation_token_limits(marked)
        if inp + reserve > ai_client.TPM_BUDGET and len(cur) > 1:
            chunks.append(cur[:-1])
            row = cur[-1]
            cur, n = [row], len(row[2]) + 1
    if cur:
        chunks.append(cur)
    return chunks


def _translation_sig(lines, src_lang, engine_prefix="captions"):
    raw = json.dumps([src_lang, engine_prefix, lines], ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


def _translation_progress_path(item, src_lang, engine_prefix):
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", f"{engine_prefix}-{src_lang}")
    return Path(item) / TRANS_DIR / f"{safe}.json"


def _translation_pieces(text):
    pieces = {}
    for m in re.finditer(r"\[\[(\d+)\]\]\s*(.*?)(?=\[\[\d+\]\]|\Z)", text, re.S):
        pieces[int(m.group(1))] = m.group(2).strip()
    return pieces


def translate_lines(lines, src_lang, engine_prefix="captions", item=None):
    """Translate [(offset, text), ...] to English, keeping offsets and line count.

    Lines are numbered [[0]], [[1]] ... before the call and matched back afterwards,
    so a model that reflows a paragraph cannot shift timestamps onto other text.
    Any length is accepted: the transcript is chunked to fit the token budget and
    progress is persisted under the item so an interrupted run resumes instead of
    re-sending completed chunks.
    """
    units = _translation_units(lines)
    chunks = _translation_chunks(units)
    sig = _translation_sig(lines, src_lang, engine_prefix)
    manifest = {"sig": sig, "src": src_lang, "engine": engine_prefix, "translations": {}}
    path = _translation_progress_path(item, src_lang, engine_prefix) if item else None
    if path and path.is_file():
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved.get("sig") == sig and isinstance(saved.get("translations"), dict):
                manifest["translations"] = saved["translations"]
        except (ValueError, OSError):
            pass
    translated = manifest["translations"]
    out = []
    for ci, ch in enumerate(chunks):
        missing = [i for i, _, _ in ch if not translated.get(str(i))]
        if missing:
            marked = "\n".join(f"[[{i}]]{t}" for i, _, t in ch) + "\n"
            input_tokens, max_tokens = _translation_token_limits(marked)
            if input_tokens + max_tokens > ai_client.TPM_BUDGET:
                raise IngestError(
                    f"translation chunk estimate ({input_tokens + max_tokens} tokens) exceeds "
                    f"configured TPM_BUDGET ({ai_client.TPM_BUDGET}); reduce the input or "
                    "adjust the account-specific budget",
                    retryable=False)
            started = time.perf_counter()
            eng = _ai_translate(marked)
            progress(f"Translation chunk {ci + 1}/{len(chunks)} returned in {time.perf_counter() - started:.1f}s")
            pieces = _translation_pieces(eng)
            lost = [i for i, _, _ in ch if not pieces.get(i)]
            if lost:
                raise IngestError(
                    f"translation lost {len(lost)} of {len(ch)} lines", retryable=True)
            translated.update({str(i): pieces[i] for i, _, _ in ch})
            if path:
                V.atomic_json_write(path, {**manifest, "complete": False})
        for i, off, _ in ch:
            out.append((off, translated[str(i)]))
        if ci < len(chunks) - 1:
            time.sleep(TRANS_GAP)                   # stay inside the provider RPM budget
    if path:
        V.atomic_json_write(path, {**manifest, "complete": True})
    ok, why = quality_gate(out)
    if not ok:
        raise IngestError(f"translated transcript failed gate: {why}", retryable=True)
    return out, "en", engine_prefix + "-translated"


def auto_ladder(meta):
    """Pick an engine ladder that always produces an English transcript.

    A non-English video never reaches the original-language audio engine:
    groq-translate returns English directly, and native captions are translated
    as text, which is far cheaper than re-downloading audio.
    """
    src = normalize_lang(meta.get("language") or meta.get("default_audio_language") or "en")
    if src != "en":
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
        "-o", str(tmp / "src.%(ext)s"), "--", url], timeout=600)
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
    # 16 kHz mono AAC at 32 kb/s: a size-based estimate avoids an extra ffprobe call.
    seconds = int(math.ceil(max(0.0, audio_path.stat().st_size * 8 / 32000.0)))
    limits = ai_client.GROQ_AUDIO_LIMITS
    try:
        rate_limit.reserve(
            kind="groq_audio", seconds=seconds, rpm=limits["rpm"], rpd=limits["rpd"],
            ash=limits["ash"], asd=limits["asd"])
    except rate_limit.RateLimitError as exc:
        raise IngestError(f"audio rate limit: {exc}", retryable=True) from exc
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
            rate_limit.note_rate_limit("groq_audio", e.headers.get("Retry-After") if e.headers else None)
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
    lang = normalize_lang(lang) or "unknown"
    return lines, lang, ("groq-translate" if translate else "groq")


# ---------------------------------------------------------------- voxtype (offline)

def voxtype_path(url, meta, tmp):
    lang = normalize_lang(meta.get("language") or meta.get("default_audio_language") or "en")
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
    if normalize_lang(lang) != "en":
        raise IngestError(f"refusing to write a non-English transcript (language={lang or 'unknown'})")
    if not lines:
        raise IngestError("refusing to write an empty transcript")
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


def ingest_single(url, library, engine="auto", instructions="", force=False, attachments=(), meta=None,
                  playlist_parent=None):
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
                duration=meta.get("duration"), url=url, thumbnail=meta.get("thumbnail"),
                **({"playlist_parent": playlist_parent} if playlist_parent else {}))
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
        errors = []
        ladder = []
        if engine == "auto":
            ladder = auto_ladder(meta)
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
                    lang = normalize_lang(lang)
                    if lang != "en":
                        src = lang
                        try:
                            lines, lang, kind = translate_lines(lines, src, kind or "captions", item=item)
                            translated_from = src
                        except IngestError as e:
                            trans_error = e.reason
                            errors.append(f"translate: {e.reason}")
                            lines, lang, kind = None, None, None
                            continue
                elif step in ("groq", "groq-translate"):
                    lines, lang, kind = groq_path(url, tmp, translate=(step == "groq-translate"))
                    lang = normalize_lang(lang)
                    if step == "groq" and lang != "en":
                        src = lang
                        try:
                            lines, lang, kind = translate_lines(lines, src, (kind or "groq") + "-text", item=item)
                            translated_from = src
                        except IngestError as e:
                            trans_error = e.reason
                            errors.append(f"translate: {e.reason}")
                            lines, lang, kind = None, None, None
                            continue
                elif step == "local":
                    lines, lang, kind = voxtype_path(url, meta, tmp)
                break
            except IngestError as e:
                errors.append(f"{step}: {e.reason}")
                if not e.retryable and step in ("groq", "groq-translate") and "auth" in e.reason:
                    break                      # bad key: local fallback still possible
                continue
        if lines is None:
            reason = "; ".join(errors) or "no English transcript was produced"
            V.set_state(item, "failed", error=reason, retryable=True)
            return {"ok": False, "slug": item.name, "path": str(item), "state": "failed",
                    "reason": reason}
        if normalize_lang(lang) != "en":
            reason = f"no English transcript was produced (language={lang or 'unknown'})"
            V.set_state(item, "failed", error=reason, retryable=True)
            return {"ok": False, "slug": item.name, "path": str(item), "state": "failed",
                    "reason": reason}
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
            r = ingest_single(ch["url"], parent, engine=engine, instructions=instructions,
                              force=force, playlist_parent=parent.name)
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
    args = ap.parse_args()
    if not V.valid_youtube_url(args.url):
        print(json.dumps({"ok": False, "reason": "invalid YouTube URL"}))
        return 2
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
