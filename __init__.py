"""video2solution — Hermes plugin registration.

Tools: vs_ingest, vs_library, vs_status, vs_set_track (toolset: video2solution).
Bundled skill: skills/workflow/SKILL.md -> loadable as video2solution:workflow.
The understanding/building stages are done by Hermes itself following that skill —
this plugin only provides the deterministic plumbing.
"""
import importlib.util
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent


def _load(mod_name, filename):
    # Explicit-path loading under unique names: the gateway already owns a core
    # `tools` module, so plain `import tools` would resolve to core, not us.
    spec = importlib.util.spec_from_file_location(mod_name, _HERE / filename)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load plugin module {filename}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


vs_schemas = _load("video2solution_schemas", "vs_schemas.py")
vs_tools = _load("video2solution_tools", "vs_tools.py")


def register(ctx):
    for name, schema, handler in (
        ("vs_ingest", vs_schemas.VS_INGEST, vs_tools.vs_ingest),
        ("vs_library", vs_schemas.VS_LIBRARY, vs_tools.vs_library),
        ("vs_status", vs_schemas.VS_STATUS, vs_tools.vs_status),
        ("vs_set_track", vs_schemas.VS_SET_TRACK, vs_tools.vs_set_track),
    ):
        ctx.register_tool(name=name, toolset="video2solution", schema=schema, handler=handler)

    skills_dir = _HERE / "skills"
    if skills_dir.is_dir():
        for child in sorted(skills_dir.iterdir()):
            skill_md = child / "SKILL.md"
            if child.is_dir() and skill_md.exists():
                ctx.register_skill(child.name, skill_md)
