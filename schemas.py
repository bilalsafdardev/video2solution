"""Tool schemas for video2solution (what the model sees)."""

VS_INGEST = {
    "name": "vs_ingest",
    "description": (
        "Ingest a YouTube video or playlist into the video2solution library. "
        "Videos: downloads ONE transcript via the engine ladder (English captions -> "
        "native captions -> Groq whisper-large-v3 -> offline voxtype), trimmed metadata, "
        "quality gate; returns item path + state. Playlists: enumerates children as queued "
        "items (ingest each child separately afterwards). Idempotent: already-ingested videos "
        "are skipped unless force=true. For the full understand->blueprint->build workflow, "
        "load skill video2solution:workflow."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "YouTube video or playlist URL"},
            "instructions": {"type": "string", "description": "Optional user instructions stored with the item; they override auto-decisions later"},
            "engine": {"type": "string", "enum": ["auto", "captions", "groq", "groq-translate", "local"],
                       "description": "auto (default) = ladder; groq-translate = English transcript via Groq translations endpoint; local = offline voxtype (English only)"},
            "attachments": {"type": "array", "items": {"type": "string"},
                            "description": "Optional absolute paths of PDFs/images/docs to copy into the item's inputs/ (<=20 files, <=50MB)"},
            "force": {"type": "boolean", "description": "Re-ingest even if already done"},
            "full": {"type": "boolean", "description": "Playlists only: ingest ALL children now (can take many minutes). Default false = enumerate only"},
        },
        "required": ["url"],
    },
}

VS_LIBRARY = {
    "name": "vs_library",
    "description": (
        "List video2solution library items with state (queued/ingesting/understanding/"
        "blueprint-ready/building/verifying/done/archived/failed), track, engine, language. "
        "Use to answer 'what's in my library' or find an item's slug. "
        "Workflow: skill video2solution:workflow."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "state": {"type": "string", "description": "Filter by state"},
            "track": {"type": "string", "description": "Filter by track (build-spec/study-notes/study-pack/playbook/briefing)"},
            "q": {"type": "string", "description": "Title substring search"},
        },
    },
}

VS_STATUS = {
    "name": "vs_status",
    "description": (
        "Full state of one library item: status.json history, intake (url/instructions/engine), "
        "files present, blueprint existence. Use before resuming or building an item."
    ),
    "parameters": {
        "type": "object",
        "properties": {"slug": {"type": "string", "description": "Item folder name (from vs_library)"}},
        "required": ["slug"],
    },
}

VS_SET_TRACK = {
    "name": "vs_set_track",
    "description": (
        "Override an item's output track (user decision wins over auto-classification): "
        "build-spec (-> working project), study-notes, study-pack, playbook, briefing (no build)."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "slug": {"type": "string"},
            "track": {"type": "string", "enum": ["build-spec", "study-notes", "study-pack", "playbook", "briefing"]},
        },
        "required": ["slug", "track"],
    },
}
