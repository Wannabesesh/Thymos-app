# Studio → «Модель»: which provider and model is her voice, and its key. Writes core/config.json (upstream) and the key
# into <root>/.env as <KEY_VAR>=... (other lines kept). The key never goes back to the page: only its last 4 characters.
import json, os, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(ROOT, "..", "core")))
import shared
from shared import PROVIDERS, provider_of

CONFIG = os.path.normpath(os.path.join(ROOT, "..", "core", "config.json"))
EXAMPLE = os.path.normpath(os.path.join(ROOT, "..", "core", "config.example.json"))
ENV = os.path.normpath(os.path.join(ROOT, "..", ".env"))
KEY_FILE = "../.env"                              # as the core reads it: relative to core/

def _cfg():
    for fp in (CONFIG, EXAMPLE):
        try: return json.load(open(fp, encoding="utf-8"))
        except (OSError, ValueError): pass
    return {"upstream": {}}

def _env_lines():
    try: return open(ENV, encoding="utf-8").read().splitlines()
    except OSError: return []

def _env_get(var):
    for line in _env_lines():
        if line.strip().startswith(var + "="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""

def _key(up):
    """The key the core would use for this block ("" if none)."""
    var = up.get("key_var") or provider_of(up).get("key_var", "")
    if os.environ.get(var): return os.environ[var]
    if up.get("key_file", KEY_FILE) == KEY_FILE: return _env_get(var)
    try: return shared.api_key(up)                # an older config pointing at another key file
    except Exception: return ""

def get():
    up = _cfg().get("upstream") or {}
    pr = provider_of(up)
    needs_key = pr.get("key") is not False
    k = _key(up) if needs_key else ""
    return {"provider": pr["id"], "model": up.get("model", pr.get("model", "")), "base_url": up.get("base_url", pr.get("base_url", "")),
            "has_key": bool(k) or not needs_key, "key_hint": ("…" + k[-4:]) if k else "",
            "providers": [{"id": i, "name": p["name"], "model": p.get("model", ""), "base_url": p.get("base_url", ""),
                           "key": p.get("key") is not False, "site": p.get("site", "")} for i, p in PROVIDERS.items()]}

def _block(provider, model, base_url):
    if provider not in PROVIDERS: raise ValueError(f"неизвестный провайдер: {provider}")
    pr = PROVIDERS[provider]
    url = (base_url or "").strip().rstrip("/") if provider == "custom" else pr["base_url"]
    if not url: raise ValueError("для своего адреса нужен URL, например http://127.0.0.1:8000/v1")
    model = (model or "").strip() or pr.get("model", "")
    if not model: raise ValueError("укажи модель")
    return {"provider": provider, "base_url": url, "model": model, "key_var": pr["key_var"], "key_file": KEY_FILE}

def _check_key(key):
    if key and any(c in key for c in "\r\n"): raise ValueError("ключ — одна строка")

def save(provider, model, key, base_url):
    blk = _block(provider, model, base_url)
    key = (key or "").strip(); _check_key(key)
    c = _cfg(); up = dict(c.get("upstream") or {})
    if not key and up.get("key_var") == blk["key_var"] and up.get("key_file", KEY_FILE) != KEY_FILE:
        blk["key_file"] = up["key_file"]          # keep reading the key from where it already is
    up.update(blk); c["upstream"] = up
    if key:
        lines = [l for l in _env_lines() if not l.strip().startswith(blk["key_var"] + "=")]
        lines.append(f"{blk['key_var']}={key}")
        tmp = ENV + ".tmp"                        # whole or not at all; on Unix readable by the owner only
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with open(fd, "w", encoding="utf-8", newline="\n") as f: f.write("\n".join(lines) + "\n")
        if os.name == "posix": os.chmod(tmp, 0o600)
        os.replace(tmp, ENV)
    shared.write_json(CONFIG, c, indent=2)
    return get()

def test(provider, model, key, base_url):
    """One short request with the given settings (key "" = the saved one): {"ok"} or the provider's own error text."""
    var = "THYMOS_TEST_KEY_" + os.urandom(4).hex()      # the key goes to shared.chat_completion via a one-off variable
    try:
        blk = _block(provider, model, base_url)
        key = (key or "").strip(); _check_key(key)
        if provider_of(blk).get("key") is not False and not key:
            saved = _cfg().get("upstream") or {}
            key = _key(saved) if saved.get("key_var") == blk["key_var"] else _key(blk)
            if not key: return {"ok": False, "error": "нет ключа"}
        os.environ[var] = key
        body = {"model": blk["model"], "max_tokens": 20, "temperature": 0, "response_format": {"type": "json_object"},
                "thinking": {"type": "disabled"}, "messages": [{"role": "user", "content": 'Ответь JSON {"ok": true}'}]}
        out = shared.chat_completion(dict(blk, key_var=var), body, 30)
        txt = (out.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        return {"ok": True, "reply": txt[:80]}
    except Exception as e:
        msg = str(e)
        if hasattr(e, "read"):
            try: msg = f"{e}: " + e.read().decode("utf-8", "replace")[:400]
            except Exception: pass
        return {"ok": False, "error": msg}
    finally:
        os.environ.pop(var, None)
