#!/usr/bin/env python3
"""Cross-process rate-limit coordination for video2solution.

Groq's limits are organization-wide, not per Python process, and separate jobs
run in separate processes (a playlist can also run three videos at once). This
module keeps one small JSON state file guarded by an OS file lock so every
process shares the same request/token/audio windows and daily counters.

Documented defaults come from https://console.groq.com/docs/rate-limits and
https://console.groq.com/docs/speech-to-text. Override them from your own Limits
page with the V2S_* environment variables in ai_client.py.
"""
import datetime
import json
import os
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl
except ImportError:  # pragma: no cover - non-POSIX fallback
    fcntl = None

import vslib as V

APP_ROOT = V.APP_ROOT
MINUTE = 60.0
DAY = 86400.0
_local_lock = threading.Lock()


class RateLimitError(Exception):
    """Raised when the shared window cannot free enough capacity in time."""


def enabled():
    """On by default in the app; off under test runners unless explicitly enabled.

    Mocked tests patch monotonic clocks and must not consume a real shared window.
    Tests for this module set V2S_SHARED_RATE=1 explicitly with a temp state path.
    """
    raw = os.environ.get("V2S_SHARED_RATE", "").strip().lower()
    if raw:
        return raw not in ("0", "false", "no", "off")
    if "unittest" in sys.modules or "pytest" in sys.modules:
        return False
    return True


def state_path():
    override = os.environ.get("V2S_RATE_STATE", "").strip()
    return Path(override) if override else APP_ROOT / "data" / "shared_rate_state.json"


def _blank():
    return {"events": {}, "daily": {}, "cooldown": {}}


@contextmanager
def _lock():
    if fcntl is None:  # pragma: no cover
        with _local_lock:
            yield
        return
    path = state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(str(path) + ".lock", "a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _read():
    try:
        data = json.loads(state_path().read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return _blank()


def _write(data):
    V.atomic_json_write(state_path(), data)


def _day(now):
    return time.strftime("%Y-%m-%d", time.localtime(now))


def seconds_until_midnight():
    """Seconds left in the local day; daily quotas reset here, not in 24h."""
    now = datetime.datetime.now()
    tomorrow = now.date() + datetime.timedelta(days=1)
    return max(0.0, (datetime.datetime.combine(tomorrow, datetime.time.min) - now).total_seconds())


def reset():
    """Clear shared state (tests and manual recovery only)."""
    if not enabled():
        return
    with _lock():
        _write(_blank())


def note_rate_limit(kind, retry_after=None):
    """Tell every process to back off after a provider 429 / Retry-After header."""
    if not enabled():
        return
    try:
        delay = max(1, int(float(retry_after))) if retry_after else 60
    except (TypeError, ValueError):
        delay = 60
    with _lock():
        state = _read()
        state.setdefault("cooldown", {})[kind] = time.time() + min(delay, 3600)
        _write(state)


def cooldown_remaining(kind):
    """Seconds left on a provider cooldown recorded by any process."""
    if not enabled():
        return 0.0
    with _lock():
        state = _read()
        return max(0.0, float(state.get("cooldown", {}).get(kind, 0)) - time.time())


def reserve(kind, tokens=0, seconds=0, rpm=0, rpd=0, tpm=0, tpd=0,
            ash=0, asd=0, max_wait=300.0):
    """Wait for a shared slot, then record this call. One event = one request.

    rpm/tpm/ash are sliding windows; rpd/tpd/asd reset at local midnight. A
    cooldown recorded by any process (Retry-After) blocks all of them.
    """
    if not enabled():
        return True
    waited = 0.0
    while True:
        with _lock():
            now = time.time()
            state = _read()
            raw = state.setdefault("events", {}).setdefault(kind, [])
            events = [e for e in raw if now - float(e[0]) < MINUTE]
            day = _day(now)
            daily = state.setdefault("daily", {}).setdefault(
                kind, {"day": day, "requests": 0, "tokens": 0, "seconds": 0})
            if daily.get("day") != day:
                daily.update(day=day, requests=0, tokens=0, seconds=0)
            waits = []
            cooldown = float(state.setdefault("cooldown", {}).get(kind, 0))
            if cooldown > now:
                waits.append(cooldown - now)
            if rpm and len(events) + 1 > rpm and events:
                waits.append(max(0.5, MINUTE - (now - float(events[0][0]))))
            if tpm and tokens:
                used = sum(float(e[1]) for e in events)
                if used + tokens > tpm:
                    need = used + tokens - tpm
                    accrued = 0.0
                    wait = MINUTE
                    for ts, tok, _ in events:
                        accrued += float(tok)
                        if accrued >= need:
                            wait = max(0.5, MINUTE - (now - float(ts)))
                            break
                    waits.append(wait)
            if ash and seconds:
                used_seconds = sum(float(e[2]) for e in events)
                if used_seconds + seconds > ash and events:
                    waits.append(max(0.5, MINUTE - (now - float(events[0][0]))))
            midnight = seconds_until_midnight()
            if rpd and daily.get("requests", 0) + 1 > rpd:
                waits.append(midnight)
            if tpd and daily.get("tokens", 0) + tokens > tpd:
                waits.append(midnight)
            if asd and daily.get("seconds", 0) + seconds > asd:
                waits.append(midnight)
            if not waits:
                break
            wait = min(waits)
        if waited + wait > max_wait:
            raise RateLimitError(
                f"{kind}: shared rate limit reached (retry after about {wait:.0f}s)")
        time.sleep(min(wait, 5.0))
        waited += min(wait, 5.0)
    with _lock():
        now = time.time()
        state = _read()
        events = state.setdefault("events", {}).setdefault(kind, [])
        events.append([now, tokens, seconds])
        state["events"][kind] = events[-5000:]
        day = _day(now)
        daily = state.setdefault("daily", {}).setdefault(
            kind, {"day": day, "requests": 0, "tokens": 0, "seconds": 0})
        if daily.get("day") != day:
            daily.update(day=day, requests=0, tokens=0, seconds=0)
        daily["requests"] += 1
        daily["tokens"] += tokens
        daily["seconds"] += seconds
        _write(state)
    return True