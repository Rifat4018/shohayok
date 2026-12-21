"""
LLM adapters with tool (function) calling, using only the standard library.

Providers (both have free tiers, no card needed at the time of writing):
  gemini  Google Gemini API  (generativelanguage.googleapis.com, key from Google AI Studio)
  groq    Groq               (api.groq.com/openai/v1, OpenAI-compatible)
  openai  any other OpenAI-compatible endpoint (base_url + key)

Model names change often, so `list_models()` asks the provider which models your key can use.
`chat()` returns a uniform dict: {"text": str, "tool_calls": [{"id", "name", "args"}], "raw": <provider message>}.
"""

import json
import re
import time
import urllib.error
import urllib.request

from . import backend as be

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
GROQ_BASE = "https://api.groq.com/openai/v1"


class LLMError(Exception):
    pass


def _http(url, body=None, headers=None, timeout=40, method=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **(headers or {})},
                                 method=method or ("POST" if data else "GET"))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")[:300]
        raise LLMError(f"HTTP {e.code}: {msg}")
    except urllib.error.URLError as e:
        raise LLMError(f"network: {e.reason}")


# ---------------------------------------------------------------------------
# Model discovery
# ---------------------------------------------------------------------------
def list_models(provider, key, base_url=None):
    if provider == "gemini":
        data = _http(f"{GEMINI_BASE}/models?key={key}&pageSize=200")
        out = [m["name"].split("/", 1)[1] for m in data.get("models", [])
               if "generateContent" in m.get("supportedGenerationMethods", [])]
        return rank_gemini(out)
    base = GROQ_BASE if provider == "groq" else (base_url or "").rstrip("/")
    data = _http(f"{base}/models", headers={"Authorization": f"Bearer {key}"})
    ids = [m["id"] for m in data.get("data", []) if m.get("active", True)]
    skip = ("whisper", "tts", "guard", "embed", "playai", "orpheus", "compound")
    ids = [i for i in ids if not any(s in i for s in skip)]
    pref = ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "openai/gpt-oss-20b", "qwen/qwen3-32b",
            "llama-3.1-8b-instant"]
    return [p for p in pref if p in ids] + sorted(i for i in ids if i not in pref)


BAD = ("image", "tts", "audio", "live", "computer-use", "embedding", "aqa", "robotics", "learnlm", "veo", "imagen",
       "thinking", "exp")


def _version(name):
    m = re.search(r"(\d+)(?:\.(\d+))?", name)
    return (int(m.group(1)), int(m.group(2) or 0)) if m else (0, 0)


def rank_gemini(names):
    """Best free-tier choices first: stable flash-lite / flash (newest version), then the rest.
    Preview, Pro and special models (computer-use, image, tts...) go last because the free tier
    often gives them no quota (HTTP 429 'limit: 0')."""
    def score(n):
        bad = any(b in n for b in BAD)
        tier = 0 if "flash-lite" in n else 1 if "flash" in n else 3 if "gemma" in n else 4
        return (bad, "preview" in n, tier, "pro" in n, tuple(-x for x in _version(n)), n)
    return sorted(set(names), key=score)


def friendly(err):
    """Turn provider errors into one short line for the UI."""
    t = str(err)
    if "429" in t:
        if "limit: 0" in t or "exceeded your current quota" in t:
            return ("429: this model has no free quota for your key. Pick a stable flash-lite / flash model "
                    "(not preview, pro or computer-use), Save, Test again.")
        return "429: free rate limit reached. Wait a minute (or until tomorrow), or use the other provider."
    if "401" in t or "403" in t or "API key not valid" in t or "invalid_api_key" in t:
        return "Key rejected (401/403). Copy the whole key again with no spaces, Save, Test."
    if "404" in t:
        return "Model not found (404). Press Find models and pick one from the list."
    if "network" in t:
        return "No connection to the AI provider. Check the internet."
    return t[:160]


# ---------------------------------------------------------------------------
# Tool schema conversion
# ---------------------------------------------------------------------------
def _gemini_schema(p):
    """OpenAPI-subset schema for Gemini (upper-case types)."""
    out = {"type": p.get("type", "object").upper()}
    if "description" in p:
        out["description"] = p["description"]
    if "enum" in p:
        out["enum"] = p["enum"]
    if "properties" in p:
        out["properties"] = {k: _gemini_schema(v) for k, v in p["properties"].items()}
    if "items" in p:
        out["items"] = _gemini_schema(p["items"])
    if "required" in p:
        out["required"] = p["required"]
    return out


# ---------------------------------------------------------------------------
# Conversations are kept in a neutral format and converted per provider:
#   {"role": "user"|"assistant", "text": str}
#   {"role": "assistant", "tool_calls": [...], "raw": provider_message}
#   {"role": "tool", "id": call_id, "name": tool_name, "result": dict}
# ---------------------------------------------------------------------------
def _to_gemini(messages):
    contents = []
    for m in messages:
        if m["role"] == "user":
            contents.append({"role": "user", "parts": [{"text": m["text"]}]})
        elif m["role"] == "assistant" and m.get("raw") and m.get("provider") == "gemini":
            contents.append(m["raw"])                       # echo verbatim (keeps thought signatures)
        elif m["role"] == "assistant":
            contents.append({"role": "model", "parts": [{"text": m.get("text") or ""}]})
        elif m["role"] == "tool":
            part = {"functionResponse": {"name": m["name"], "response": {"result": m["result"]}}}
            if contents and contents[-1]["role"] == "user" and "functionResponse" in contents[-1]["parts"][0]:
                contents[-1]["parts"].append(part)
            else:
                contents.append({"role": "user", "parts": [part]})
    return contents


def _to_openai(messages, system):
    out = [{"role": "system", "content": system}]
    for m in messages:
        if m["role"] == "user":
            out.append({"role": "user", "content": m["text"]})
        elif m["role"] == "assistant" and m.get("raw") and m.get("provider") != "gemini":
            out.append(m["raw"])
        elif m["role"] == "assistant":
            out.append({"role": "assistant", "content": m.get("text") or ""})
        elif m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": m["id"], "content": json.dumps(m["result"], ensure_ascii=False)})
    return out


def chat(provider, key, model, system, messages, tools, base_url=None, max_tokens=700, temperature=0.3):
    t0 = time.time()
    if provider == "gemini":
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": _to_gemini(messages),
                "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature}}
        if tools:
            body["tools"] = [{"functionDeclarations": [
                {"name": t["name"], "description": t["description"], "parameters": _gemini_schema(t["parameters"])}
                for t in tools]}]
        data = _http(f"{GEMINI_BASE}/models/{model}:generateContent?key={key}", body)
        cands = data.get("candidates") or []
        if not cands:
            raise LLMError(f"no candidates: {json.dumps(data)[:200]}")
        content = cands[0].get("content") or {"role": "model", "parts": []}
        content.setdefault("role", "model")
        text = "".join(p.get("text", "") for p in content.get("parts", []) if not p.get("thought"))
        calls = [{"id": f"g{i}", "name": p["functionCall"]["name"], "args": p["functionCall"].get("args") or {}}
                 for i, p in enumerate(content.get("parts", [])) if "functionCall" in p]
        usage = data.get("usageMetadata", {})
        res = {"text": text.strip(), "tool_calls": calls, "raw": content, "provider": "gemini",
               "tokens": usage.get("totalTokenCount")}
    else:
        base = GROQ_BASE if provider == "groq" else (base_url or "").rstrip("/")
        body = {"model": model, "messages": _to_openai(messages, system), "max_tokens": max_tokens,
                "temperature": temperature}
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
            body["tool_choice"] = "auto"
        data = _http(f"{base}/chat/completions", body, {"Authorization": f"Bearer {key}"})
        msg = data["choices"][0]["message"]
        calls = []
        for c in msg.get("tool_calls") or []:
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except ValueError:
                args = {}
            calls.append({"id": c["id"], "name": c["function"]["name"], "args": args})
        raw = {"role": "assistant", "content": msg.get("content") or ""}
        if msg.get("tool_calls"):
            raw["tool_calls"] = msg["tool_calls"]
        res = {"text": (msg.get("content") or "").strip(), "tool_calls": calls, "raw": raw, "provider": provider,
               "tokens": (data.get("usage") or {}).get("total_tokens")}
    res["ms"] = int((time.time() - t0) * 1000)
    res["model"] = model
    be.log("ai", f"{provider}:{model}", f"{len(res['tool_calls'])} tool call(s), {res['ms']} ms, tokens {res.get('tokens')}")
    return res


def configured_chain(cfg):
    """Providers to try in order, from config. Each: (provider, key, model, base_url)."""
    a = cfg.get("ai", {})
    chain = []
    for p in a.get("chain", []):
        if p.get("enabled") and p.get("api_key") and p.get("model"):
            chain.append((p["provider"], p["api_key"], p["model"], p.get("base_url")))
    return chain
