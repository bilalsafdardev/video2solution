"""video2solution — Hermes plugin registration.

Tools: vs_ingest, vs_library, vs_status, vs_set_track (toolset: video2solution).
Bundled skill: skills/workflow/SKILL.md -> loadable as video2solution:workflow.
The understanding/building stages are done by Hermes itself following that skill —
this plugin only provides the deterministic plumbing.
"""
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import schemas  # noqa: E402
import tools    # noqa: E402


def register(ctx):
    for name, schema, handler in (
        ("vs_ingest", schemas.VS_INGEST, tools.vs_ingest),
        ("vs_library", schemas.VS_LIBRARY, tools.vs_library),
        ("vs_status", schemas.VS_STATUS, tools.vs_status),
        ("vs_set_track", schemas.VS_SET_TRACK, tools.vs_set_track),
    ):
        ctx.register_tool(name=name, toolset="video2solution", schema=schema, handler=handler)

    skills_dir = _HERE / "skills"
    if skills_dir.is_dir():
        for child in sorted(skills_dir.iterdir()):
            skill_md = child / "SKILL.md"
            if child.is_dir() and skill_md.exists():
                ctx.register_skill(child.name, skill_md)
