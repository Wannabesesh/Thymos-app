# What both the core and Thymos Studio need: calls to an OpenAI-compatible provider, JSON files, time zones,
# and cleaning the client's instructions out of the player's message. Studio imports this file from core/.
import io, json, os, re, datetime, urllib.error, urllib.request

CORE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------- files
def read_json(fp, default=None):
    try: return json.load(open(fp, encoding="utf-8"))
    except Exception: return default

def write_json(fp, obj, indent=None):
    json.dump(obj, open(fp, "w", encoding="utf-8"), ensure_ascii=False, indent=indent)

# ---------------------------------------------------------------- provider (the voice, her life, the sensor)
# providers.json: ready settings per provider. A config without "provider" is DeepSeek (older configs work as they are).
PROVIDERS = {k: dict(v, id=k) for k, v in (read_json(os.path.join(CORE, "providers.json"), {}) or {}).items()}

def provider_of(up):
    """The provider entry for a config block ({"provider": id, ...}); an unknown id is "custom"."""
    pid = up.get("provider") or "deepseek"
    return PROVIDERS.get(pid) or PROVIDERS["custom"]

def adapt_body(up, body):
    """A copy of the request body without what this provider does not take: DeepSeek's "thinking" goes only to a
    provider marked "thinking": true, "response_format" not to one marked "json_mode": false."""
    pr, out = provider_of(up), dict(body)
    if not pr.get("thinking"): out.pop("thinking", None)
    if pr.get("json_mode") is False: out.pop("response_format", None)
    return out

def key_ready(up):
    """Can the core call this provider: it needs no key (Ollama) or the key is found."""
    try: return provider_of(up).get("key") is False or bool(api_key(up))
    except Exception: return False

def api_key(up):
    """A provider block's key ({key_var, key_file}): the environment first, then the key file (relative to core/).
    A provider that needs no key (Ollama) gets ""."""
    if provider_of(up).get("key") is False: return ""
    var = up["key_var"]
    if os.environ.get(var): return os.environ[var]
    kf = os.path.normpath(os.path.join(CORE, up.get("key_file", "../.env")))
    for line in (open(kf, encoding="utf-8") if os.path.exists(kf) else []):
        if line.strip().startswith(var + "="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError(f"no API key: set {var} or put {var}=... into {kf}")

# A parameter the provider rejected with HTTP 400 is dropped (max_tokens renamed) and the call is retried once;
# remembered per base_url for the life of the process, so later calls do not hit the same 400.
RETRYABLE = ("thinking", "response_format", "temperature", "max_tokens")
DROPPED = {}                                     # base_url -> set of parameter names

def _without(body, gone):
    out = dict(body)
    for k in gone:
        if k in out:
            v = out.pop(k)
            if k == "max_tokens": out["max_completion_tokens"] = v
    return out

def _post(url, key, body, timeout):
    hdr = {"Content-Type": "application/json", **({"Authorization": "Bearer " + key} if key else {})}
    req = urllib.request.Request(url, json.dumps(body).encode(), hdr)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())

def chat_completion(up, body, timeout):
    """POST <base_url>/chat/completions with the provider's key; the parsed response."""
    base = up["base_url"].rstrip("/")
    key, gone = api_key(up), DROPPED.setdefault(base, set())
    body = _without(adapt_body(up, body), gone)
    for _ in range(len(RETRYABLE) + 1):         # a provider names one rejected parameter per 400: drop it and go again
        try:
            return _post(base + "/chat/completions", key, body, timeout)
        except urllib.error.HTTPError as e:
            if e.code != 400: raise
            raw = e.read(); e.close(); text = raw.decode("utf-8", "replace")
            bad = [k for k in RETRYABLE if k in body and re.search(r"\b" + k + r"\b", text)]
            if not bad: raise urllib.error.HTTPError(e.url, e.code, e.msg, e.hdrs, io.BytesIO(raw)) from None
            gone.update(bad)
            body = _without(body, bad)
    raise RuntimeError("the provider kept rejecting parameters")

def json_in(txt):
    """The JSON object inside a model's answer (models like to wrap it in prose or ```)."""
    m = re.search(r"\{.*\}", txt, re.S)
    if not m: raise ValueError("JSON не закрыт")
    return json.loads(m.group(0), strict=False)


def chat_json(up, messages, max_tokens, temperature, timeout, tries=3, log=print, extra=None):
    """A JSON object from the model. A broken answer is asked again: with more room if it was cut off, a little colder
    otherwise (Russian text with "quotes" inside a string is the usual way a model breaks its own JSON)."""
    body = {"model": up["model"], "temperature": temperature, "max_tokens": max_tokens,
            "response_format": {"type": "json_object"}, "messages": messages, **(extra or {})}
    for attempt in range(tries):
        ch = chat_completion(up, body, timeout)["choices"][0]
        try:
            return json_in(ch["message"]["content"] or "")
        except ValueError as e:
            if attempt == tries - 1: raise
            log(f"broken JSON from {up['model']} ({e}; finish={ch.get('finish_reason')}), asking again")
            if ch.get("finish_reason") == "length": body["max_tokens"] = int(body["max_tokens"] * 1.5)
            body["temperature"] = max(0.3, body["temperature"] - 0.2)

# ---------------------------------------------------------------- time zones (hours from UTC)
def pc_utc():
    return round(datetime.datetime.now().astimezone().utcoffset().total_seconds() / 3600, 2)

def char_utc(p):
    """Her UTC offset: "tz_char" if set (Studio card), else the older "tz_shift_h" counted from this PC's zone."""
    return float(p["tz_char"]) if p.get("tz_char") is not None else pc_utc() + float(p.get("tz_shift_h", 0))

# ---------------------------------------------------------------- the player's message
# Clients (chat-app presets, "post-history instructions") glue instructions FOR THE MODEL onto the player's message,
# e.g. "Продолжи текущую сцену… Выдай сам ответ для игры без плана…". They are not the player's words:
# the sensor must not measure them and the core must not treat them as a request.
META_RX = re.compile(
    r"(продолж\w*\s+(текущ\w*\s+)?(сцен|ролев|историю|игр)|сохрани\s+положени|выдай\s+(сам\s+)?ответ|без\s+плана|"
    r"отч[её]т\w*\s+о\s+проверк|авторск\w+\s+разбор|границы\s+(их\s+)?знани|ответ\w*\s+(только\s+)?(за|от лица)\s+|"
    r"не\s+пиши\s+за\s+|\{\{(char|user)\}\}|"
    r"continue\s+the\s+(scene|roleplay|story)|write\s+(the\s+)?next\s+(reply|response)|stay\s+in\s+character|"
    r"do\s+not\s+(write|speak|act)\s+(for|as)\s|\[(system|ooc|instruction)[^\]]*\]|^\s*\(\(?ooc)", re.I | re.M)

def strip_meta(text):
    """Drop trailing paragraphs that are instructions to the model; keep the player's own words."""
    paras = re.split(r"\n\s*\n", text.strip())
    while len(paras) > 1 and META_RX.search(paras[-1]):
        paras.pop()
    out = "\n\n".join(paras)
    return out if out.strip() else text
