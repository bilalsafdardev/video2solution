#!/usr/bin/env python3
"""Topic groups shared by library items and uploaded documents. Local only."""
import vslib as V

REGISTRY = V.APP_ROOT / "data" / "groups.json"
KINDS = ("documents", "videos", "courses", "playlists", "shorts")


def slugify(name, maxlen=48):
    return V.slugify(name, maxlen=maxlen, fallback="group")


def load():
    data = V.read_json(REGISTRY, {})
    if not isinstance(data, dict) or not isinstance(data.get("groups"), list):
        return {"groups": []}
    return data


def save(data):
    V.atomic_json_write(REGISTRY, data)


def list_groups():
    return [g for g in load()["groups"] if not g.get("removed")]


def find(value):
    key = str(value or "").strip()
    if not key:
        return None
    for group in list_groups():
        if group.get("id") == key or group.get("id") == slugify(key):
            return group
    for group in list_groups():
        if str(group.get("name", "")).casefold() == key.casefold():
            return group
    for group in list_groups():
        aliases = [str(a).casefold() for a in group.get("aliases", [])]
        if key.casefold() in aliases or slugify(key) in aliases:
            return group
    return None


def ensure(name, kind="documents"):
    """Return the existing group or create one; id is stable from the name."""
    name = str(name or "").strip()
    if not name:
        return None
    existing = find(name)
    if existing:
        return existing
    kind = kind if kind in KINDS else "documents"
    data = load()
    entry = {"id": slugify(name), "name": name[:120], "kind": kind,
             "created": V.now_iso(), "removed": False, "aliases": []}
    if any(g.get("id") == entry["id"] for g in data["groups"]):
        entry["id"] = f"{entry['id']}-{len(data['groups']) + 1}"
    data["groups"].append(entry)
    save(data)
    return entry


def remove(group_id):
    """Soft-delete a group; items and documents keep their labels."""
    data = load()
    for group in data["groups"]:
        if group.get("id") == group_id and not group.get("removed"):
            group["removed"] = True
            save(data)
            return group
    return None


def rename(group_id, name):
    name = str(name or "").strip()
    if not name:
        return None
    data = load()
    for group in data["groups"]:
        if group.get("id") == group_id:
            previous = str(group.get("name", "")).strip()
            aliases = list(group.get("aliases", []))
            if previous and previous.casefold() != name.casefold():
                aliases.append(previous)
            group["aliases"] = list(dict.fromkeys(a for a in aliases if a))
            group["name"] = name[:120]
            save(data)
            return group
    return None
