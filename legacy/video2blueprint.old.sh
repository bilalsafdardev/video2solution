#!/usr/bin/env bash
# video2blueprint — Turn a YouTube video/playlist into a buildable automation.
# Pipeline: extract (video-extract.sh) -> opencode run (blueprint + scaffold).
#
# Usage: video2blueprint <URL> [options]
#   --model <name>     Blueprint model (default: opencode/big-pickle)
#   --frames <N>       Screen frames to extract (0-12; auto = only for vision
#                      models like Gemini, 0 otherwise)
#   --privacy <mode>   local | cloud (default: local)
#   --no-build         BLUEPRINT.md only; skip code scaffolding
#   --playlist         Force playlist handling (auto-detected)
#   --no-log           Skip daily-note logging
#   --open             Open the result (BLUEPRINT.md / INDEX.md) when done
#   --category <cat>   Force classification: automation|learning|talk|unknown
#   --classify-only    Classify and stop (no LLM run)
#   --prompt <file>    Use an explicit prompt template file
#   --models           List configured models and exit
#   -h, --help         Show help

set -euo pipefail

VAULT_PATH="$HOME/Work/Obsidian Dump"
EXTRACT_SCRIPT="$VAULT_PATH/03-System/Scripts/video-extract.sh"
BLUEBASE="$HOME/Work/video-blueprints"
PROMPT_TEMPLATE="$BLUEBASE/.prompt.md"
LEARNING_TEMPLATE="$BLUEBASE/.prompt-learning.md"
TALK_TEMPLATE="$BLUEBASE/.prompt-talk.md"
CLASSIFIER="$BLUEBASE/.tools/classify.py"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}"
DEFAULT_MODEL="opencode/big-pickle"

MODEL="$DEFAULT_MODEL"
PRIVACY="local"
FRAMES="auto"
NO_BUILD=0
PLAYLIST_MODE=0
NO_LOG=0
OPEN=0
CLASSIFY_ONLY=0
CATEGORY=""
PROMPT_OVERRIDE=""
URL=""

log() { echo "[video2blueprint] $*" >&2; }
die() { echo "[video2blueprint] ERROR: $*" >&2; exit 1; }

usage() {
  sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'
  exit 0
}

list_models() {
  python3 - <<'PY'
import json, os
p = os.path.expanduser("~/.local/state/opencode/model.json")
try:
    d = json.load(open(p))
except Exception:
    print("no model history found at", p); raise SystemExit
seen = []
for m in d.get("recent", []):
    mid = m.get("modelID", "?")
    pid = m.get("providerID", "?")
    key = f"{pid}/{mid}"
    if key not in seen:
        seen.append(key)
for k in seen:
    print(k)
PY
}

slugify() {
  python3 - "$1" <<'PY'
import re, sys, unicodedata
s = sys.argv[1].strip().lower()
s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
print(s or "video")
PY
}

cleanup() { rm -rf "$STAGE" || true; }
STAGE=""

# Split a long transcript into ordered ~38K-char chunks (2K overlap) so the
# model reads each file fully instead of hitting a truncated Read.
chunk_transcript() {
  local transcript="$1" chunks_dir="$2"
  python3 - "$transcript" "$chunks_dir" <<'PY'
import os, sys
src, cdir = sys.argv[1], sys.argv[2]
body = open(src, encoding="utf-8").read()
body = body.split("---\n", 2)[-1].strip()
CHUNK, OVERLAP = 38000, 2000
STEP = CHUNK - OVERLAP
n = max(1, -(-len(body) // STEP)) if body else 1
os.makedirs(cdir, exist_ok=True)
if len(body) <= CHUNK or n <= 1:
    open(os.path.join(cdir, "transcript-001.md"), "w", encoding="utf-8").write(body + "\n")
    print(1)
    raise SystemExit
for i in range(n):
    start = i * STEP
    end = min(len(body), start + CHUNK)
    chunk = body[start:end]
    if end < len(body):
        cut = chunk.rfind("\n[")
        if cut > len(chunk) - 6000:  # keep a solid overlap
            chunk = chunk[:cut]
    open(os.path.join(cdir, f"transcript-{i+1:03d}.md"), "w", encoding="utf-8").write(chunk + "\n")
print(n)
PY
}

maybe_chunk() {
  local final="$1"
  local tsrc="$final/extract/transcript.md"
  [ -f "$tsrc" ] || return 0
  local size
  size="$(python3 -c 'import sys;print(len(open(sys.argv[1],encoding="utf-8").read()))' "$tsrc")"
  if [ "$size" -gt 40000 ]; then
    log "long transcript ($size chars); splitting into ordered chunks..."
    local n
    n="$(chunk_transcript "$tsrc" "$final/chunks")"
    log "transcript split into $n ordered chunks (chunks/transcript-*.md)"
  fi
}

category_to_template() {
  case "$1" in
    learning) echo "$LEARNING_TEMPLATE" ;;
    talk)     echo "$TALK_TEMPLATE" ;;
    *)        echo "$PROMPT_TEMPLATE" ;;
  esac
}

# Determine category for an extracted video dir; prints the category.
# Precedence: --category > --prompt override (forces unknown) > classifier.
resolve_category() {
  local vdir="$1"
  local out="$vdir/classification.json"
  if [ -n "$CATEGORY" ]; then
    log "classify: forced --category $CATEGORY"
    echo "$CATEGORY"
    return 0
  fi
  if [ -n "$PROMPT_OVERRIDE" ]; then
    log "classify: skipped (--prompt override)"
    echo "unknown"
    return 0
  fi
  local tsrc="$vdir/extract/transcript.md"
  local mjson="$vdir/extract/meta.json"
  if [ ! -f "$tsrc" ] || [ ! -f "$mjson" ]; then
    log "classify: no transcript/meta; defaulting to unknown"
    echo "unknown"
    return 0
  fi
  local cls_out
  if ! cls_out="$(python3 "$CLASSIFIER" "$tsrc" "$mjson" "$out" 2>&1)"; then
    log "classify: classifier failed ($cls_out); defaulting to unknown"
    echo "unknown"
    return 0
  fi
  log "classify: $cls_out"
  local catg
  catg="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("category","unknown"))' "$out" 2>/dev/null || echo unknown)"
  echo "$catg"
}

# Re-add the category column to metadata.csv (main wrote a 4-column version).
# Source per row: the video dir's classification.json (NN- prefix match), else
# forced CATEGORY, else "unknown". Runs before generate_index.
rebuild_metadata() {
  local final="$1"
  python3 - "$final/metadata.csv" "$final" "$CATEGORY" <<'PY'
import csv, glob, json, os, sys
csv_path, root, forced = sys.argv[1], sys.argv[2], sys.argv[3]
rows = list(csv.DictReader(open(csv_path)))
with open(csv_path, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["n", "video_id", "title", "url", "category"])
    for r in rows:
        cat = forced if forced else "unknown"
        if not forced:
            n = f"{int(r.get('n', 0)):02d}"
            hits = glob.glob(os.path.join(root, f"{n}-*"))
            if hits:
                j = os.path.join(hits[0], "classification.json")
                if os.path.isfile(j):
                    try:
                        cat = json.load(open(j)).get("category", "unknown")
                    except (ValueError, OSError):
                        cat = "unknown"
        w.writerow([r.get("n", ""), r.get("video_id", ""), r.get("title", ""), r.get("url", ""), cat])
print(f"metadata.csv rebuilt: {len(rows)} rows, category column added")
PY
  log "metadata.csv updated (category column)"
}

parse_args() {
  while [ $# -gt 0 ]; do
    case "$1" in
      --model) MODEL="$2"; shift 2 ;;
      --frames) FRAMES="$2"; shift 2 ;;
      --privacy) PRIVACY="$2"; shift 2 ;;
      --no-build) NO_BUILD=1; shift ;;
      --playlist) PLAYLIST_MODE=1; shift ;;
      --no-log) NO_LOG=1; shift ;;
      --open) OPEN=1; shift ;;
      --category)
        if [ $# -lt 2 ]; then
          die "--category requires a value: automation|learning|talk|unknown"
        fi
        CATEGORY="$2"; shift 2 ;;
      --classify-only) CLASSIFY_ONLY=1; shift ;;
      --prompt) PROMPT_OVERRIDE="$2"; shift 2 ;;
      --models) list_models; exit 0 ;;
      -h|--help) usage ;;
      *) URL="$1"; shift ;;
    esac
  done
  [ -n "$URL" ] || { usage; exit 1; }
}

is_playlist() {
  [[ "$URL" =~ playlist|/playlists/ ]] && [ -n "${URL##*watch?v=*}" ]
}

frames_for_content() {
  # Inspect tags/title for code-heavy signals -> extract frames.
  python3 - "$1" <<'PY'
import json, re, sys
d = json.load(open(sys.argv[1]))
s = f"{d.get('title','')} {d.get('description','') or ''}"
if re.search(r"build|install|setup|tutorial|how.?to|api|cli|command|config|code|docker|kubernetes|deploy|script|automate", s, re.I):
    print(5)
else:
    print(0)
PY
}

model_vision() {
  # Only gemini models are known to accept image input; others get no frames
  # unless the user passes --frames explicitly.
  [[ "$MODEL" == *gemini* ]]
}

extract_single() {
  local url="$1" out="$2"
  log "extracting: $url"
  bash "$EXTRACT_SCRIPT" "$url" --outdir "$out"
  if [ -f "$out/meta.json" ]; then
    local title frames
    title="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("title",""))' "$out/meta.json")"
    if [ "$FRAMES" != "auto" ] && [ "$FRAMES" -gt 0 ]; then
      bash "$EXTRACT_SCRIPT" "$url" --outdir "$out" --frames "$FRAMES"
    elif [ "$FRAMES" = "auto" ] && model_vision; then
      frames="$(frames_for_content "$out/meta.json")"
      if [ "$frames" -gt 0 ]; then
        log "visual content detected; extracting $frames frames"
        bash "$EXTRACT_SCRIPT" "$url" --outdir "$out" --frames "$frames"
      fi
    fi
  fi
}

extract_playlist() {
  local url="$1" stage="$2"
  mkdir -p "$stage/list"
  log "detecting playlist..."
  yt-dlp -J --flat-playlist --no-warnings "$url" > "$stage/list/playlist.json" 2>/dev/null \
    || die "could not read playlist"
  python3 - "$stage/list/playlist.json" "$stage/list" <<'PY'
import json, os, sys
d = json.load(open(sys.argv[1]))
entries = d.get("entries") or []
out = []
for e in entries:
    if not e:
        continue
    out.append({"id": e.get("id"), "title": e.get("title") or "<untitled>"})
with open(os.path.join(sys.argv[2], "entries.json"), "w") as f:
    json.dump(out, f, indent=2)
print(len(out))
PY
}

run_playlist() {
  local final="$1"
  local count i id title slug vdir catg prompt task
  count="$(python3 -c 'import json,sys;print(len(json.load(open(sys.argv[1]))))' "$final/list/entries.json")"
  log "playlist: $count videos — processing each independently"
  for i in $(seq 1 "$count"); do
    id="$(python3 -c 'import json,sys;e=json.load(open(sys.argv[1]))[int(sys.argv[2])-1];print(e["id"])' "$final/list/entries.json" "$i")"
    title="$(python3 -c 'import json,sys;e=json.load(open(sys.argv[1]))[int(sys.argv[2])-1];print(e["title"])' "$final/list/entries.json" "$i")"
    slug="$(slugify "$title")"
    vdir="$final/$(printf '%02d' "$i")-${slug}"
    mkdir -p "$vdir"
    log "[$i/$count] $title"
    extract_single "https://www.youtube.com/watch?v=$id" "$vdir/extract" 2>&1 | sed 's/^/  /'
    catg="$(resolve_category "$vdir")"
    if [ -n "$PROMPT_OVERRIDE" ]; then
      prompt="$PROMPT_OVERRIDE"
    else
      prompt="$(category_to_template "$catg")"
    fi
    cp "$prompt" "$vdir/PROMPT.md"
    maybe_chunk "$vdir"
    if [ "$CLASSIFY_ONLY" -eq 1 ]; then
      log "[$i/$count] classify-only; skipping opencode"
      continue
    fi
    task="Follow the instructions in ./PROMPT.md to produce BLUEPRINT.md"
    if [ "$NO_BUILD" -eq 1 ] || { [ -z "$PROMPT_OVERRIDE" ] && [ "$catg" != "automation" ] && [ "$catg" != "unknown" ]; }; then
      task="$task. Blueprint only — do NOT scaffold src/."
    else
      task="$task and scaffold a working automation under ./src/."
    fi
    if (cd "$vdir" && opencode run -m "$MODEL" --auto "$task"); then
      log "[$i/$count] blueprint done"
    else
      log "[$i/$count] WARNING: opencode failed — see $vdir/BLUEPRINT.md"
    fi
  done
  rebuild_metadata "$final"
  generate_index "$final"
}

generate_index() {
  local final="$1"
  python3 - "$final/metadata.csv" "$final" <<'PY'
import csv, os, sys, glob
csv_path, root = sys.argv[1], sys.argv[2]
entries = list(csv.DictReader(open(csv_path)))
lines = ["# Playlist Index\n"]
for i, e in enumerate(entries, 1):
    vid_id = e.get("video_id", "")
    title = e.get("title", "")
    n = f"{i:02d}"
    hits = glob.glob(os.path.join(root, f"{n}-*"))
    vdir = hits[0] if hits else ""
    lines.append(f"## {n}. {title}")
    lines.append(f"- URL: <https://www.youtube.com/watch?v={vid_id}>")
    cat = e.get("category", "")
    if cat:
        lines.append(f"- Category: `{cat}`")
    bp = os.path.join(vdir, "BLUEPRINT.md") if vdir else ""
    if bp and os.path.isfile(bp):
        lines.append(f"- Blueprint: `{os.path.relpath(bp, root)}`")
    else:
        lines.append("- Blueprint: pending")
    lines.append("")
open(os.path.join(root, "INDEX.md"), "w").write("\n".join(lines))
print(f"[index] {len(entries)} videos indexed")
PY
  log "INDEX.md written"
}

log_daily() {
  local entry="$1"
  local day dir
  day="$(date +%Y-%m-%d)"
  dir="$VAULT_PATH/04-Records/Daily"
  mkdir -p "$dir"
  local note="$dir/$day.md"
  if [ ! -f "$note" ]; then
    bash "$VAULT_PATH/03-System/Scripts/daily-log.sh" >/dev/null 2>&1 || true
  fi
  if [ -f "$note" ]; then
    printf '%s\n' "- $entry" >> "$note"
  fi
}

main() {
  parse_args "$@"
  [ -f "$PROMPT_TEMPLATE" ] || die "missing prompt template: $PROMPT_TEMPLATE"
  [ -f "$EXTRACT_SCRIPT" ] || die "missing extractor: $EXTRACT_SCRIPT"
  [ -f "$CLASSIFIER" ] || die "missing classifier: $CLASSIFIER"
  case "$CATEGORY" in
    ""|automation|learning|talk|unknown) ;;
    *) die "invalid --category: $CATEGORY (automation|learning|talk|unknown)" ;;
  esac

  STAGE="$(mktemp -d "$BLUEBASE/.stage-XXXXXX")"
  trap 'cleanup' EXIT

  local is_pl=0
  if [ "$PLAYLIST_MODE" -eq 1 ] || is_playlist; then is_pl=1; fi

  local slug="unprocessed"
  if [ "$is_pl" -eq 1 ]; then
    extract_playlist "$URL" "$STAGE"
    # metadata.csv from entries.json
    python3 - "$STAGE/list/entries.json" "$STAGE/metadata.csv" <<'PYEOF'
import csv, json, sys
e = json.load(open(sys.argv[1]))
with open(sys.argv[2], "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["n", "video_id", "title", "url"])
    for i, v in enumerate(e, 1):
        w.writerow([i, v["id"], v["title"], f"https://www.youtube.com/watch?v={v['id']}"])
PYEOF
    slug="$(python3 -c 'import json,sys;print((json.load(open(sys.argv[1])) or {}).get("title","playlist") or "playlist")' "$STAGE/list/playlist.json" 2>/dev/null | tr '[:upper:] ' '[:lower:]-' | tr -cd '[:alnum:]-' | head -c 60)"
    slug="${slug:-playlist}"
  else
    extract_single "$URL" "$STAGE/extract"
    slug="$(slugify "$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1])).get("title","video"))' "$STAGE/extract/meta.json" 2>/dev/null || echo video)")"
  fi

  local final="$BLUEBASE/$slug"
  local k=1
  while [ -e "$final" ]; do
    final="$BLUEBASE/${slug}-${k}"; k=$((k+1))
  done
  mkdir -p "$final"

  if [ "$is_pl" -eq 1 ]; then
    mv "$STAGE/list" "$final/" 2>/dev/null || true
    mv "$STAGE/metadata.csv" "$final/" 2>/dev/null || true
    run_playlist "$final"
  else
    mv "$STAGE/extract" "$final/"
    local catg prompt
    catg="$(resolve_category "$final")"
    if [ -n "$PROMPT_OVERRIDE" ]; then
      prompt="$PROMPT_OVERRIDE"
    else
      prompt="$(category_to_template "$catg")"
    fi
    cp "$prompt" "$final/PROMPT.md"
    maybe_chunk "$final"

    log "project: $final"
    log "model:   $MODEL (privacy: $PRIVACY)"

    local task="Follow the instructions in ./PROMPT.md to produce BLUEPRINT.md"
    if [ "$NO_BUILD" -eq 1 ] || { [ -z "$PROMPT_OVERRIDE" ] && [ "$catg" != "automation" ] && [ "$catg" != "unknown" ]; }; then
      task="$task. Blueprint only — do NOT scaffold src/."
    else
      task="$task and scaffold a working automation under ./src/."
    fi

    if [ "$CLASSIFY_ONLY" -eq 1 ]; then
      log "classify-only; skipping opencode"
    else
      # opencode run is non-interactive; --auto approves file writes inside this
      # project dir. The PROMPT forbids network/install/git.
      log "running opencode ($MODEL)..."
      if (cd "$final" && opencode run -m "$MODEL" --auto "$task"); then
        log "opencode done"
      else
        log "WARNING: opencode exited non-zero (see BLUEPRINT.md in $final)"
      fi
    fi

    if [ -f "$final/BLUEPRINT.md" ]; then
      log "BLUEPRINT.md written"
    else
      log "WARNING: BLUEPRINT.md not found in $final"
    fi
  fi

  if [ "$NO_LOG" -eq 0 ]; then
    log_daily "video2blueprint: $slug ($MODEL) -> $final"
  fi

  log "done. inspect: $final/BLUEPRINT.md"

  if [ "$OPEN" -eq 1 ]; then
    local target="$final/BLUEPRINT.md"
    if [ "$is_pl" -eq 1 ]; then target="$final/INDEX.md"; fi
    if [ -f "$target" ] && command -v xdg-open >/dev/null 2>&1 \
       && { [ -n "${WAYLAND_DISPLAY:-}" ] || [ -n "${DISPLAY:-}" ]; }; then
      log "opening $target"
      xdg-open "$target" >/dev/null 2>&1 &
    else
      log "cannot open; path: $target"
    fi
  fi
}

main "$@"