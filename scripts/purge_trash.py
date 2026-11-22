#!/usr/bin/env python3
"""CLI for the trash purge. Usage: scripts/purge_trash.py [--dry-run] [--json]"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import trash as T  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="Purge big/media files old enough from trash/")
    ap.add_argument("--dry-run", action="store_true", help="report only; delete nothing")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    a = ap.parse_args()
    rows = T.sweep(dry_run=a.dry_run)
    if a.json:
        print(json.dumps({"ok": True, "dry_run": a.dry_run, "count": len(rows), "removed": rows},
                         ensure_ascii=False))
    else:
        print(f"{'would purge' if a.dry_run else 'purged'} {len(rows)} file(s)")
        for r in rows:
            print(f"  {r['path']} ({r['bytes']} bytes, {r['age_hours']}h, {r['reason']})")


if __name__ == "__main__":
    main()
