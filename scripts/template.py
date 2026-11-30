#!/usr/bin/env python3
"""Minimal, dependency-free loader for the app's small template files.

Supports only what templates/*.yaml use: top-level `key: value` lines,
quoted string values, and `  - "quoted string"` list items. No PyYAML needed.
"""
import json
import re
from pathlib import Path

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"


def _scalar(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] in "\"'" and raw[-1] == raw[0]:
        try:
            return json.loads(raw) if raw[0] == '"' else raw[1:-1]
        except ValueError:
            return raw[1:-1]
    return raw


def available_templates():
    return sorted(p.stem for p in TEMPLATES_DIR.glob("*.yaml"))


def load_template(name):
    """Return {'name', ...} or None when the template does not exist."""
    if not name:
        return None
    path = TEMPLATES_DIR / f"{Path(str(name)).stem}.yaml"
    if not path.is_file():
        return None
    data = {}
    current_list = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        item = re.match(r"^\s+-\s+(.*)$", raw)
        if item and current_list:
            data[current_list].append(_scalar(item.group(1)))
            continue
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$", raw)
        if not match:
            continue
        key, value = match.group(1), match.group(2).strip()
        if not value:
            data[key] = []
            current_list = key
        else:
            data[key] = _scalar(value)
            current_list = None
    data["name"] = data.get("name") or path.stem
    if "required_result" in data:
        data["required_result"] = tuple(data["required_result"])
    return data
