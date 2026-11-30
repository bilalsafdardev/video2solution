#!/usr/bin/env python3
"""Stand-alone deliverable builder step.

Local, no daemon. Delegates to document_builder, which writes an intent-aware
Markdown document (guide / directive / note / prompt) grounded in the item's
transcript and converted documents. Always emits a .md artifact.
"""
import argparse
import json
from pathlib import Path

import document_builder as DB
import vslib as V


def read(path, limit=None):
    p = Path(path)
    if not p.is_file():
        return ""
    text = p.read_text(encoding="utf-8", errors="replace")
    return text[:limit] if limit is not None else text


def build(item, instruction, docs, target, workflow, output_type="auto", allow_ai=True):
    return DB.build(item, instruction, docs, target, workflow, output_type=output_type,
                    allow_ai=allow_ai)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--item", required=True)
    ap.add_argument("--instruction", required=True, help="text or path to a text file")
    ap.add_argument("--docs", nargs="*", default=[])
    ap.add_argument("--target", default="AI agent")
    ap.add_argument("--workflow", choices=["A", "B"], default="A")
    ap.add_argument("--deep", action="store_true")
    ap.add_argument("--output-type", choices=("auto", *DB.OUTPUT_TYPES), default="auto")
    ap.add_argument("--template", default="")
    ap.add_argument("--out")
    a = ap.parse_args()
    item = Path(a.item)
    instr = read(a.instruction) if Path(a.instruction).is_file() else a.instruction
    text, meta = DB.build_meta(item, instr, a.docs, a.target, a.workflow, deep=a.deep,
                               output_type=a.output_type, template=a.template)
    out = Path(a.out or DB.OUTPUT_FILES[meta["intent"]])
    if not out.is_absolute():
        out = item / out
    if not DB.is_complete(text, meta["intent"]):
        raise SystemExit("deliverable failed the completion check — not written")
    V.backup_before_overwrite(out)
    V.atomic_write_text(out, text)
    print(json.dumps({"ok": True, "prompt": str(out), "output_file": out.name,
                      "output_type": meta["intent"], "chars": len(text),
                      "engine": meta["engine"], "intent": meta["intent"],
                      "ai_error": meta.get("ai_error"),
                      "extraction_engine": meta.get("extraction_engine"),
                      "chunks": meta.get("chunks"), "citations": meta.get("citations"),
                      "warnings": meta.get("warnings")}))


if __name__ == "__main__":
    main()
