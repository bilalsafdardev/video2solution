#!/usr/bin/env python3
"""S4 step (e): move legacy JSON registries into trash/ after a verified backup.

Nothing is deleted. Requires V2S_STORE=sqlite, a migrated DB with runs, and a
backup directory. The app no longer reads or writes these registries in that
mode; legacy mode still uses them.
"""
import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import store  # noqa: E402

APP_ROOT = Path(__file__).resolve().parents[1]
NAMES = ("documents.json", "groups.json", "records.json")


class NotEligible(RuntimeError):
    """Preconditions for retirement were not met."""


def _eligible(data, db, backups):
    if os.environ.get("V2S_STORE", "").strip().lower() != "sqlite":
        return "V2S_STORE must be sqlite"
    if not Path(backups).is_dir():
        return "no verified backup directory"
    if not Path(db).is_file():
        return "no migrated store"
    s = store.Store(db)
    try:
        if not s.list_runs(include_deleted=True):
            return "store has no runs"
    finally:
        s.close()
    return None


def run(data, db, backups, trash, apply=False):
    data = Path(data)
    present = [name for name in NAMES if (data / name).is_file()]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-%f")
    destination = Path(trash) / f"legacy-{stamp}"
    plan = {"files": present, "destination": str(destination), "applied": False}
    if not apply:
        return plan
    reason = _eligible(data, db, backups)
    if reason:
        raise NotEligible(reason)
    destination.mkdir(parents=True, exist_ok=False)
    for name in present:
        shutil.move(str(data / name), str(destination / name))
    plan["applied"] = True
    return plan


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default=str(APP_ROOT / "data"))
    ap.add_argument("--db", default=str(store.DB_PATH))
    ap.add_argument("--backups", default=str(APP_ROOT / "backups"))
    ap.add_argument("--trash", default=str(APP_ROOT / "trash"))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    print(json.dumps(run(args.data, args.db, args.backups, args.trash,
                         apply=args.apply), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
