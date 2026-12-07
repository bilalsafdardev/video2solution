#!/usr/bin/env python3
"""video2solution — one small AI client for prompt synthesis. Stdlib only.

Groq first (OpenAI-compatible chat completions). An optional OpenRouter
fallback is added only after Groq is verified with a real call.

Keys come from the app's own .env (loaded by vslib) and are never printed,
logged, or committed. On 429 the caller must stop and mark the stage
retryable — this module never retries in a loop.
"""
import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vslib as V  # noqa: E402  (import loads the app's .env)
import rate_limit  # noqa: E402

APP_ROOT = V.APP_ROOT
LOG_PATH = APP_ROOT / "data" / "ai_calls.jsonl"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = os.environ.get("V2S_AI_MODEL", "openai/gpt-oss-120b")
# Free-tier fallback confirmed against the live OpenRouter model list.
OPENROUTER_MODEL = os.environ.get("V2S_OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free")
USER_AGENT = "video2solution/1.0"
# Local request-size pacing only; actual provider limits vary by account/model.
# Reserve input + output conservatively and configure to your account with V2S_TPM_BUDGET.
TPM_BUDGET = int(os.environ.get("V2S_TPM_BUDGET", "6000"))
# Conservative room for message framing and estimator error (chars / 3.5 is not a tokenizer).
BUDGET_HEADROOM = int(os.environ.get("V2S_BUDGET_HEADROOM", "128"))
MIN_OUTPUT_RESERVE = 128
# Documented Groq base limits (organization-level, not per process). Override with env
# vars after checking your own Limits page: https://console.groq.com/docs/rate-limits
GROQ_TEXT_LIMITS = {
    "rpm": int(os.environ.get("V2S_GROQ_TEXT_RPM", "30")),
    "rpd": int(os.environ.get("V2S_GROQ_TEXT_RPD", "1000")),
    "tpd": int(os.environ.get("V2S_GROQ_TEXT_TPD", "200000")),
}
GROQ_AUDIO_LIMITS = {
    "rpm": int(os.environ.get("V2S_GROQ_AUDIO_RPM", "20")),
    "rpd": int(os.environ.get("V2S_GROQ_AUDIO_RPD", "2000")),
    "ash": int(os.environ.get("V2S_GROQ_AUDIO_ASH", "7200")),
    "asd": int(os.environ.get("V2S_GROQ_AUDIO_ASD", "28800")),
}
OPENROUTER_LIMITS = {
    "rpm": int(os.environ.get("V2S_OPENROUTER_RPM", "20")),
    "rpd": int(os.environ.get("V2S_OPENROUTER_FREE_RPD", "50")),
}
_rate_lock = threading.Lock()
_rate_window = []  # [(monotonic_ts, estimated_tokens)]


def _est_tokens(*texts, reserve=0):
    """Conservative estimate: Groq's own 413 counted ~3.5 chars per token."""
    chars = sum(len(t) for t in texts if t)
    return max(1, int(chars / 3.5)) + int(reserve)


def request_budget(prompt, system=None, max_tokens=2048):
    """Split a request estimate into input tokens and output reserve, reported separately."""
    chars = sum(len(t) for t in (prompt, system) if t)
    return {
        "input_tokens": max(1, int(chars / 3.5)),
        "output_reserve": int(max_tokens),
        "total": max(1, int(chars / 3.5)) + int(max_tokens),
        "budget": TPM_BUDGET,
        "headroom": BUDGET_HEADROOM,
    }


def _reserve(prompt, system, max_tokens, provider="groq"):
    """Block until this call fits the rolling token budget and shared provider quotas."""
    parts = request_budget(prompt, system, max_tokens)
    est = parts["total"] + BUDGET_HEADROOM
    if est > TPM_BUDGET:
        raise AIError(
            f"request too large: input estimate ({parts['input_tokens']} tokens) + "
            f"output reserve ({parts['output_reserve']} tokens) + headroom "
            f"({BUDGET_HEADROOM}) exceeds configured TPM_BUDGET ({TPM_BUDGET}); "
            "compress the evidence brief or reduce the output token limit",
            retryable=False, provider=provider, code="oversized")
    while True:
        with _rate_lock:
            now = time.monotonic()
            while _rate_window and now - _rate_window[0][0] >= 60:
                _rate_window.pop(0)
            used = sum(tok for _, tok in _rate_window)
            if used + est <= TPM_BUDGET:
                break
            need = used + est - TPM_BUDGET
            wait = 60.0
            accrued = 0
            for ts, tok in _rate_window:
                accrued += tok
                if accrued >= need:
                    wait = max(0.0, 60.0 - (now - ts))
                    break
        time.sleep(min(max(wait, 0.5), 5.0))
    if provider == "openrouter":
        limits = OPENROUTER_LIMITS
        kind = "openrouter_text"
    else:
        limits = GROQ_TEXT_LIMITS
        kind = "groq_text"
    cooling = rate_limit.cooldown_remaining(kind)
    if cooling > 0:
        raise AIError(
            f"{kind} is cooling down for {cooling:.0f}s after a provider rate limit",
            retryable=True, provider=provider, code="rate_limit")
    try:
        rate_limit.reserve(
            kind, tokens=parts["total"], rpm=limits["rpm"], rpd=limits["rpd"],
            tpm=TPM_BUDGET, tpd=limits.get("tpd", 0))
    except rate_limit.RateLimitError as exc:
        raise AIError(str(exc), retryable=True, provider=provider,
                      code="rate_limit") from exc
    # Only now that both budgets accepted the call does this process spend its
    # local tokens; a rejected or cooled-down request costs nothing.
    with _rate_lock:
        now = time.monotonic()
        while _rate_window and now - _rate_window[0][0] >= 60:
            _rate_window.pop(0)
        _rate_window.append((now, est))
    return est


class AIError(Exception):
    def __init__(self, reason, retryable=False, provider=None, status=None,
                 truncated=False, retry_after=None, code=None):
        super().__init__(reason)
        self.reason = reason
        self.retryable = retryable
        self.provider = provider
        self.status = status
        self.truncated = truncated
        self.retry_after = retry_after
        self.code = code


def _log(entry):
    """Append one redacted call record. Never logs keys or message content."""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    entry = {k: v for k, v in entry.items() if k not in ("key", "authorization", "prompt", "system")}
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _key(name):
    return os.environ.get(name, "").strip() or None


def has_key(provider="groq"):
    """True when the app's own .env provides that provider's key."""
    name = {"groq": "GROQ_API_KEY", "openrouter": "OPENROUTER_API_KEY"}.get(provider, provider)
    return bool(_key(name))


def _post_json(url, payload, headers, timeout=180):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, json.loads(body), int((time.perf_counter() - started) * 1000)
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        retry_after = e.headers.get("Retry-After") if e.headers else None
        e.close()
        return e.code, {"error": detail, "retry_after": retry_after}, int(
            (time.perf_counter() - started) * 1000)
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        return None, {"error": str(e)}, int((time.perf_counter() - started) * 1000)


def _extract_response(data):
    try:
        choice = data["choices"][0]
        return choice["message"]["content"], choice.get("finish_reason")
    except (KeyError, IndexError, TypeError):
        raise AIError(f"unexpected response shape: {str(data)[:200]}")


def groq_complete(prompt, system=None, model=None, max_tokens=2048):
    key = _key("GROQ_API_KEY")
    if not key:
        raise AIError("no GROQ_API_KEY in the app's own .env", retryable=False,
                      provider="groq", code="missing_key")
    payload = {"model": model or DEFAULT_MODEL, "messages": [], "max_tokens": max_tokens}
    if system:
        payload["messages"].append({"role": "system", "content": system})
    payload["messages"].append({"role": "user", "content": prompt})
    headers = {"Authorization": "Bearer " + key, "User-Agent": USER_AGENT,
               "Content-Type": "application/json"}
    status, data, ms = _post_json(GROQ_URL, payload, headers)
    base = {"ts": V.now_iso(), "provider": "groq", "model": payload["model"],
            "latency_ms": ms, "prompt_chars": len(prompt), "system_chars": len(system or "")}
    if status == 200:
        text, finish = _extract_response(data)
        _log({**base, "status": 200, "response_chars": len(text),
              "finish_reason": finish, "endpoint": "chat/completions"})
        if finish == "length":
            raise AIError("Groq response truncated (finish_reason=length): output hit "
                          "max_tokens — raise MAX_OUTPUT_TOKENS or split the task",
                          retryable=False, provider="groq", status=200, truncated=True)
        return text
    if status == 429:
        _log({**base, "status": 429, "error": "rate limit"})
        rate_limit.note_rate_limit("groq_text", data.get("retry_after"))
        retry_after = data.get("retry_after")
        hint = f"; Retry-After: {retry_after}" if retry_after else ""
        raise AIError(f"Groq rate limit (429){hint} — stop and mark retryable; never loop",
                      retryable=True, provider="groq", status=429,
                      retry_after=retry_after)
    if status in (401, 403):
        _log({**base, "status": status, "error": "auth failed"})
        raise AIError(f"Groq auth failed ({status}) — check GROQ_API_KEY in the app's own .env",
                      retryable=False, provider="groq", status=status)
    if status and status >= 500:
        _log({**base, "status": status, "error": data.get("error", "")[:200]})
        raise AIError(f"Groq HTTP {status}: {data.get('error', '')[:200]}",
                      retryable=True, provider="groq", status=status)
    _log({**base, "status": status, "error": str(data.get("error", status))[:200]})
    raise AIError(f"Groq request failed: {data.get('error', status)}",
                  retryable=status is None, provider="groq", status=status)


def openrouter_complete(prompt, system=None, max_tokens=2048):
    key = _key("OPENROUTER_API_KEY")
    if not key:
        raise AIError("no OPENROUTER_API_KEY in the app's own .env", code="missing_key",
                      retryable=False, provider="openrouter")
    payload = {"model": OPENROUTER_MODEL, "messages": [], "max_tokens": max_tokens}
    if system:
        payload["messages"].append({"role": "system", "content": system})
    payload["messages"].append({"role": "user", "content": prompt})
    headers = {"Authorization": "Bearer " + key, "User-Agent": USER_AGENT,
               "Content-Type": "application/json", "HTTP-Referer": "http://127.0.0.1",
               "X-Title": "video2solution"}
    status, data, ms = _post_json(OPENROUTER_URL, payload, headers)
    base = {"ts": V.now_iso(), "provider": "openrouter", "model": OPENROUTER_MODEL,
            "latency_ms": ms, "prompt_chars": len(prompt), "system_chars": len(system or "")}
    if status == 200:
        text, finish = _extract_response(data)
        _log({**base, "status": 200, "response_chars": len(text),
              "finish_reason": finish, "endpoint": "chat/completions"})
        if finish == "length":
            raise AIError("OpenRouter response truncated (finish_reason=length)",
                          retryable=False, provider="openrouter", status=200, truncated=True)
        return text
    if status == 429:
        _log({**base, "status": 429, "error": "rate limit"})
        rate_limit.note_rate_limit("openrouter_text", data.get("retry_after"))
        retry_after = data.get("retry_after")
        hint = f"; Retry-After: {retry_after}" if retry_after else ""
        raise AIError(f"OpenRouter rate limit (429){hint} — stop and mark retryable; never loop",
                      retryable=True, provider="openrouter", status=429,
                      retry_after=retry_after)
    if status in (401, 403):
        _log({**base, "status": status, "error": "auth failed"})
        raise AIError(f"OpenRouter auth failed ({status}) — check OPENROUTER_API_KEY in the app's own .env",
                      retryable=False, provider="openrouter", status=status)
    _log({**base, "status": status, "error": str(data.get("error", status))[:200]})
    raise AIError(f"OpenRouter request failed: {data.get('error', status)}",
                  retryable=status is None or (status and status >= 500),
                  provider="openrouter", status=status)


def complete(prompt, system=None, model=None, max_tokens=2048):
    """Groq first; OpenRouter is a separate provider with its own budgets/quota.

    The local size check is applied per provider, so a prompt rejected by Groq's
    guard can still reach OpenRouter when that key is configured. A Groq cooldown
    (429 / Retry-After) never blocks the other provider.
    """
    try:
        _reserve(prompt, system, max_tokens, provider="groq")
        return groq_complete(prompt, system=system, model=model, max_tokens=max_tokens)
    except AIError as exc:
        code = getattr(exc, "code", None)
        missing_groq = code == "missing_key" or "no GROQ_API_KEY" in exc.reason
        oversized = code == "oversized" or "request too large" in exc.reason
        rate_limited = code == "rate_limit" or exc.status == 429
        truncated = code == "truncated" or getattr(exc, "truncated", False)
        provider_down = exc.retryable and exc.provider == "groq"
        # Truncation/oversize/rate-limit can be provider-specific; try the other
        # free provider once when a key is configured. No loop.
        if ((rate_limited or missing_groq or oversized or provider_down or truncated)
                and _key("OPENROUTER_API_KEY")):
            _reserve(prompt, system, max_tokens, provider="openrouter")
            return openrouter_complete(prompt, system=system, max_tokens=max_tokens)
        raise


def main():
    ap = argparse.ArgumentParser(description="video2solution AI client (Groq)")
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--system", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--max-tokens", type=int, default=2048)
    a = ap.parse_args()
    try:
        text = complete(a.prompt, system=a.system, model=a.model, max_tokens=a.max_tokens)
    except AIError as e:
        print(json.dumps({"ok": False, "error": e.reason, "retryable": e.retryable,
                          "provider": e.provider}))
        return 1
    print(text)
    print(json.dumps({"ok": True, "chars": len(text), "logged": str(LOG_PATH)}), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())