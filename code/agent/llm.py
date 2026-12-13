"""Minimal provider-agnostic LLM client (OpenAI-compatible chat API).

Default provider: Google Gemini free tier via its OpenAI-compatible endpoint.
- Key comes from GEMINI_API_KEY (or is injected by a proxy; any placeholder works then).
- Every response is cached on disk by a hash of (model, messages, params) so reruns are free
  and deterministic.
- Usage (calls, tokens, cache hits) is recorded for evaluation/usage_report.md.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = os.environ.get("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai")
DEFAULT_MODEL = os.environ.get("LLM_MODEL", "gemini-3.5-flash")
# Free-tier daily quotas are per model; when one is exhausted, the same request moves to the next model.
FALLBACKS = [m for m in os.environ.get("LLM_FALLBACKS", "gemini-3.1-flash-lite,gemma-4-26b-a4b-it,gemma-4-31b-it,"
                                       "gemini-3-flash-preview,gemini-3.5-flash").split(",") if m]
_EXHAUSTED: set = set()
CACHE_DIR = Path(os.environ.get("LLM_CACHE_DIR", Path(__file__).resolve().parent.parent / ".llm_cache"))

_lock = threading.Lock()
USAGE: dict[str, dict] = {}
_rate_lock = threading.Lock()
_next_slot = [0.0]
RPM = float(os.environ.get("LLM_RPM", "12"))


def _wait_slot():
    """Space live calls evenly across threads to stay inside free-tier requests-per-minute."""
    with _rate_lock:
        now = time.time()
        slot = max(now, _next_slot[0])
        _next_slot[0] = slot + 60.0 / RPM
    if slot > now:
        time.sleep(slot - now)


def _record(model, usage, cached):
    with _lock:
        u = USAGE.setdefault(model, {"calls": 0, "cache_hits": 0, "prompt_tokens": 0, "completion_tokens": 0})
        if cached:
            u["cache_hits"] += 1
            return
        u["calls"] += 1
        u["prompt_tokens"] += int((usage or {}).get("prompt_tokens") or 0)
        u["completion_tokens"] += int((usage or {}).get("completion_tokens") or 0)


def image_part(path: str | Path, mime: str | None = None) -> dict:
    p = Path(path)
    mime = mime or {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp"}.get(
        p.suffix.lower().lstrip("."), "image/jpeg")
    b64 = base64.b64encode(p.read_bytes()).decode()
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}}


# LLM_REDO_MODELS: cached answers produced by these fallback models are retried on the requested model
REDO_MODELS = {m.strip() for m in os.environ.get("LLM_REDO_MODELS", "").split(",") if m.strip()}


def chat(messages: list[dict], model: str | None = None, json_mode: bool = False, temperature: float = 0.0,
         max_tokens: int | None = None, retries: int = 6, timeout: int = 180) -> dict:
    """Return {"text", "json" (if json_mode), "usage", "cached", "model"}."""
    model = model or DEFAULT_MODEL
    body = {"model": model, "messages": messages, "temperature": temperature}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if max_tokens:
        body["max_tokens"] = max_tokens
    key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cpath = CACHE_DIR / f"{key}.json"
    stale = None
    if cpath.exists():
        out = json.loads(cpath.read_text())
        if out.get("failed"):
            # this exact call failed on every model in the recorded run: replay the failure so reruns are identical
            if not os.environ.get("LLM_RETRY_FAILED"):
                raise RuntimeError("replayed failure: " + out.get("error", "")[:300])
            cpath.unlink()
            return chat(messages, model, json_mode, temperature, max_tokens, retries, timeout)
        if out.get("model", model) in REDO_MODELS:
            stale = out  # answered by a weaker fallback earlier: try the requested model again, keep this if it fails
        else:
            _record(out.get("model", model), out.get("usage"), True)
            out["cached"] = True
            return out
    if stale is not None:
        try:
            return _live(body, model, json_mode, retries, timeout, cpath, chain=[model] + [
                m for m in FALLBACKS if m != model and m not in REDO_MODELS])
        except Exception:
            cpath.write_text(json.dumps(stale))  # never lose the earlier answer (a failure marker may have replaced it)
            _record(stale.get("model", model), stale.get("usage"), True)
            stale["cached"] = True
            return stale
    return _live(body, model, json_mode, retries, timeout, cpath)


def _live(body, model, json_mode, retries, timeout, cpath, chain=None):
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("LLM_API_KEY") or "proxy-injected"
    chain = chain or [model] + [m for m in FALLBACKS if m != model]
    resp, used, last_err = None, None, None
    for m in chain:
        if m in _EXHAUSTED:
            continue
        req_data = json.dumps(dict(body, model=m)).encode()
        delay = 4.0
        for attempt in range(retries):
            _wait_slot()
            req = urllib.request.Request(f"{BASE_URL}/chat/completions", data=req_data, method="POST",
                                         headers={"Content-Type": "application/json",
                                                  "Authorization": f"Bearer {api_key}"})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    resp = json.loads(r.read())
                used = m
                break
            except urllib.error.HTTPError as e:
                raw = e.read()[:4000].decode("utf-8", "replace")
                last_err = f"{m} HTTP {e.code}: {raw}"
                low = raw.lower()
                if e.code == 429 and ("per day" in low or "perday" in low.replace(" ", "")
                                      or ("quota" in low and "per minute" not in low and "perminute" not in low)):
                    with _lock:
                        _EXHAUSTED.add(m)          # daily quota gone: move to the next model
                    if os.environ.get("LLM_VERBOSE"):
                        print(f"[llm] {m} daily quota exhausted, falling back", flush=True)
                    break
                if e.code == 503 and attempt >= 1:   # overloaded: try the next model instead of waiting
                    break
                if e.code in (429, 500, 502, 503, 504):
                    if os.environ.get("LLM_VERBOSE"):
                        print(f"[llm] {m} retry after {last_err[:200]}", flush=True)
                    time.sleep(delay)
                    delay = min(delay * 2, 60)
                    continue
                if e.code == 404:              # model not offered to this key
                    with _lock:
                        _EXHAUSTED.add(m)
                    break
                raise RuntimeError(last_err) from None
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                last_err = repr(e)
                time.sleep(delay)
                delay = min(delay * 2, 60)
        if resp is not None:
            break
    if resp is None:
        if not os.environ.get("LLM_NO_FAIL_MARKERS"):
            cpath.write_text(json.dumps({"failed": True, "error": str(last_err)[:2000]}))
        raise RuntimeError(f"LLM call failed on all models: {last_err}")
    model = used

    import re as _re
    text = _re.sub(r"<thought>.*?</thought>", "", resp["choices"][0]["message"].get("content") or "", flags=_re.S).strip()
    out = {"text": text, "usage": resp.get("usage", {}), "model": model}
    if json_mode:
        out["json"] = parse_json(text)
    cpath.write_text(json.dumps(out))
    _record(model, out["usage"], False)
    out["cached"] = False
    return out


def parse_json(text: str):
    import re as _re
    t = _re.sub(r"<thought>.*?</thought>", "", text, flags=_re.S).strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        t = t.rsplit("```", 1)[0]
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        s, e = t.find("{"), t.rfind("}")
        if s >= 0 and e > s:
            return json.loads(t[s:e + 1])
        raise


def usage_summary() -> dict:
    with _lock:
        return json.loads(json.dumps(USAGE))
