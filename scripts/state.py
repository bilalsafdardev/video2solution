#!/usr/bin/env python3
"""State transition CLI for the workflow skill.
Usage: state.py SLUG STATE [--track T] [--error MSG] [--library P]
Valid states: queued ingesting understanding blueprint-ready building verifying done archived failed
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vslib as V
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vs_tools import _resolve, _library  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug")
    ap.add_argument("state", choices=V.STATES)
    ap.add_argument("--track")
    ap.add_argument("--error")
    ap.add_argument("--library")
    args = ap.parse_args()
    lib = Path(args.library).expanduser() if args.library else _library()
    item = _resolve(lib, args.slug)
    if item is None:
        print(json.dumps({"ok": False, "error": "item not found"}))
        return 1
    extra = {}
    if args.track:
        extra["track"] = args.track
    if args.error is not None:
        extra["error"] = args.error or None
    st = V.set_state(item, args.state, **extra)
    print(json.dumps({"ok": True, "slug": item.name, "state": st["state"], "track": st.get("track")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
