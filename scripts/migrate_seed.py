#!/usr/bin/env python3
"""One-shot seed migration: old video-blueprints library -> library-seed (COPY, not move).

Merges by video_id into the new structure (Blueprint.md §3.4):
- 15 LinkedIn course blueprints -> children of the enumerated playlist parent
- bash-in-100-seconds blueprint+src -> the freshly Groq-ingested item (same video id)
- bash course blueprint+chunks+src -> new top-level item
- school video transcript (salvaged from ~/Work) -> new item, state=understanding
Old roots are NOT touched. Run: migrate_seed.py [--library PATH]
"""
import argparse
import json
import re
import shutil
import sys
from typing import Any
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vslib as V

OLD = Path.home() / "Projects" / "video-blueprints"
SCHOOL = Path.home() / "Work" / "video-blueprints" / "here-s-how-i-m-fixing-school"
TRACK_MAP = {"learning": "study-notes", "automation": "build-spec", "talk": "briefing", "unknown": "study-notes"}
WRONG_PLAYLIST = "linkedin-freelancing-complete-course-pl-PLddXDOtiaRnF6ts65jYdectpqw21eg5cG"


def old_meta(item):
    return V.read_json(item / "extract" / "meta.json", {}) or {}


def copy_transcript(src_item, dst_item, engine="legacy"):
    src = src_item / "extract" / "transcript.md"
    if not src.exists():
        return False
    text = src.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("---"):
        meta = old_meta(src_item)
        fm = {"video_id": meta.get("id"), "title": meta.get("title"),
              "language": "unknown", "engine": engine,
              "source_url": meta.get("webpage_url"), "ingested_at": V.now_iso()}
        text = "---\n" + "\n".join(f"{k}: {json.dumps(v, ensure_ascii=False)}" for k, v in fm.items()) + "\n---\n\n" + text
    (dst_item / "transcript.md").write_text(text, encoding="utf-8")
    return True


def migrate_item(old_item, dst_item, default_track="study-notes", keep_engine=False):
    dst_item.mkdir(parents=True, exist_ok=True)
    meta = old_meta(old_item)
    V.atomic_json_write(dst_item / "meta.json", V.trim_meta(meta))
    cls = V.read_json(old_item / "classification.json", {}) or {}
    track = TRACK_MAP.get(str(cls.get("category") or ""), default_track)
    has_bp = (old_item / "BLUEPRINT.md").exists()
    if has_bp:
        shutil.copy2(old_item / "BLUEPRINT.md", dst_item / "BLUEPRINT.md")
    if (old_item / "src").is_dir():
        shutil.copytree(old_item / "src", dst_item / "src", dirs_exist_ok=True)
        track = "build-spec"
    if (old_item / "chunks").is_dir():
        shutil.copytree(old_item / "chunks", dst_item / "chunks", dirs_exist_ok=True)
    st = V.load_status(dst_item)
    if not keep_engine or not st.get("engine"):
        copy_transcript(old_item, dst_item)
        st["engine"] = "legacy"
    st.update({"video_id": meta.get("id"), "title": meta.get("title"),
               "duration": meta.get("duration"), "track": track,
               "url": meta.get("webpage_url"), "migrated_from": str(old_item)})
    V.atomic_json_write(dst_item / "status.json", st)
    V.set_state(dst_item, "blueprint-ready" if has_bp else "understanding", track=track)
    return has_bp


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--library", default=str(Path(__file__).resolve().parent.parent / "library-seed"))
    args = ap.parse_args()
    lib = Path(args.library)
    report: dict[str, Any] = {"blueprints": 0, "items": 0, "states": {}}

    # find playlist parent (the 15-child course)
    parent = None
    for d in lib.iterdir():
        pl = V.read_json(d / "playlist.json")
        if pl and len(pl.get("children", [])) == 15:
            parent = d
            break
    if parent is None:
        print("ERROR: 15-child playlist parent not found — run ingest --enum-only first", file=sys.stderr)
        return 1
    by_vid = {c["video_id"]: parent / c["slug"]
              for c in (V.read_json(parent / "playlist.json") or {}).get("children", [])}

    # 1) LinkedIn course children
    course = OLD / "linkedin-freelancing-course"
    for old_item in sorted(course.iterdir()):
        if not old_item.is_dir() or not re.match(r"^\d\d-", old_item.name):
            continue
        vid = old_meta(old_item).get("id")
        dst = by_vid.get(vid)
        if dst is None:
            print(f"WARN: no playlist child for {vid} ({old_item.name})", file=sys.stderr)
            continue
        if migrate_item(old_item, dst):
            report["blueprints"] += 1
        report["items"] += 1

    # 2) bash-in-100-seconds -> merge into fresh Groq item
    old_b100 = OLD / "bash-in-100-seconds"
    vid = old_meta(old_b100).get("id")
    dst = V.find_by_video_id(lib, vid) if vid else None
    if dst:
        if migrate_item(old_b100, dst, default_track="build-spec", keep_engine=True):
            report["blueprints"] += 1
        report["items"] += 1

    # 3) bash course -> new top-level item
    old_bc = OLD / "the-complete-bash-scripting-course-full-length-guide-to-learning-the-bash-shell"
    meta = old_meta(old_bc)
    dst = lib / f"{V.slugify(meta.get('title') or 'bash-course')}-{meta.get('id')}"
    if migrate_item(old_bc, dst, default_track="build-spec"):
        report["blueprints"] += 1
    report["items"] += 1

    # 4) school video salvage
    if SCHOOL.is_dir():
        meta = V.read_json(SCHOOL / "extract" / "meta.json", {}) or {}
        dst = lib / f"{V.slugify(meta.get('title') or 'school')}-{meta.get('id')}"
        dst.mkdir(parents=True, exist_ok=True)
        V.atomic_json_write(dst / "meta.json", V.trim_meta(meta))
        copy_transcript(SCHOOL, dst)
        V.set_state(dst, "understanding", video_id=meta.get("id"), title=meta.get("title"),
                    duration=meta.get("duration"), engine="legacy", track=None,
                    url=meta.get("webpage_url"), migrated_from=str(SCHOOL))
        report["items"] += 1

    # 5) remove wrong 1-child playlist stub (test artifact)
    wrong = lib / WRONG_PLAYLIST
    if wrong.is_dir():
        shutil.rmtree(wrong)

    V.rollup_playlist(parent)
    rows = V.list_items(lib)
    report["total_rows"] = len(rows)
    for r in rows:
        report["states"][r["state"]] = report["states"].get(r["state"], 0) + 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
