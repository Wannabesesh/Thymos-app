# Thymos's own chat (the phone app): chats live here, in studio/chats/<id>.json; every turn sends the core the whole
# history with the chat's and profile's ids (core/proxy.py resolve_chat / resolve_profile), the way an external chat client would.
# A turn is a list of blocks {"k": "act"|"say", "t": text}: the player never types *asterisks*, the app adds them.
import json, os, re, time, urllib.request, hashlib, threading, functools
import studio_api
from shared import core_token     # core/ is on the path (studio_api.py)

ROOT = os.path.dirname(os.path.abspath(__file__))
CHATS = os.path.join(ROOT, "chats")
FREQS = ("rare", "sometimes", "often")
WRITE = threading.RLock()        # every change of a chat file (a turn, a poll) is read-modify-write under this lock


def locked(fn):
    @functools.wraps(fn)
    def run(*a, **k):
        with WRITE: return fn(*a, **k)
    return run


# ---------------------------------------------------------------- blocks <-> text the core reads
def blocks_to_text(blocks):
    parts = []
    for b in blocks or []:
        t = str(b.get("t") or "").strip().strip("*").strip()
        if t: parts.append(f"*{t}*" if b.get("k") == "act" else t)
    return "\n\n".join(parts)


ACT_RX = re.compile(r"\*([^*\n][^*]*?)\*")

def text_to_blocks(text):
    """`*action*` -> act, the rest -> say, in order. Unpaired asterisks stay as they are, inside a say block."""
    out, pos = [], 0
    text = str(text or "")
    if text.count("*") % 2: return [{"k": "say", "t": text.strip()}] if text.strip() else []
    for m in ACT_RX.finditer(text):
        say = text[pos:m.start()].strip()
        if say: out.append({"k": "say", "t": say})
        out.append({"k": "act", "t": m.group(1).strip()})
        pos = m.end()
    tail = text[pos:].strip()
    if tail: out.append({"k": "say", "t": tail})
    return out


# ---------------------------------------------------------------- the system text: preset + card + lorebook
MACRO_RX = re.compile(r"\{\{\s*(char|user)\s*\}\}", re.I)

def macros(text, char_name, user_name):
    """Card macros {{char}} / {{user}} (SillyTavern-style cards use them) -> real names."""
    return MACRO_RX.sub(lambda m: char_name if m.group(1).lower() == "char" else user_name, str(text or ""))

def system_text(char, player, recent):
    """Preset + card + lorebook entries whose keys appear in the recent messages + who the player is."""
    seen = " ".join(recent or []).lower()
    lore = [e.get("content", "").strip() for e in char.get("lorebook") or []
            if e.get("content") and any(k and k.lower() in seen for k in e.get("keys") or [])]
    parts = [studio_api.preset_prompt(char),
             "\n".join(x for x in (char.get("name", ""), char.get("description", ""), char.get("personality", "")) if x),
             ("Сценарий: " + char["scenario"]) if char.get("scenario") else "",
             "\n\n".join(lore)]
    if player:
        parts.append(f"Собеседник: {player.get('name', '')}" + (f". {player['about']}" if player.get("about") else ""))
    return macros("\n\n".join(p for p in parts if p and p.strip()), char.get("name", ""), (player or {}).get("name", ""))


# ---------------------------------------------------------------- storage
def _path(cid): return os.path.join(CHATS, studio_api.safe_id(cid) + ".json")

def _save(ch):
    os.makedirs(CHATS, exist_ok=True)
    tmp = _path(ch["id"]) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(ch, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _path(ch["id"]))

def get_chat(cid):
    with open(_path(cid), encoding="utf-8") as f: return json.load(f)

def _plain(m): return blocks_to_text(m.get("blocks")).replace("*", "")

def list_chats():
    out = []
    if not os.path.isdir(CHATS): return out
    for fn in os.listdir(CHATS):
        if not fn.endswith(".json"): continue
        try: ch = get_chat(fn[:-5])
        except Exception: continue
        ms = ch.get("messages") or []
        last = ms[-1] if ms else {}
        out.append({"id": ch["id"], "char": ch.get("char"), "name": ch.get("name") or "", "portrait": ch.get("portrait"),
                    "created": ch.get("created", 0),
                    "last": _plain(last)[:120], "t": last.get("t", ch.get("created", 0)), "texting": ch.get("texting", False),
                    "unread": sum(1 for m in ms if m.get("role") == "her" and m.get("t", 0) > ch.get("seen", 0))})
    return sorted(out, key=lambda c: -c["t"])

@locked
def mark_seen(cid):
    ch = get_chat(cid); ch["seen"] = time.time(); _save(ch); return ch

def _profile_of(pid): return studio_api._profile(pid)

def _is_texting(ch): return bool(_profile_of(ch.get("profile")).get("messenger_style"))

MAX_GAMES = 3          # saved games per character

def room_for(char_id, drop=None):
    """A new game with this character: None if there is room. At MAX_GAMES the one he has not played the longest has to
    go — returned for him to confirm; with drop= its id (confirmed) it is deleted and there is room."""
    games = [c for c in list_chats() if c.get("char") == char_id]       # most recently played first
    if len(games) < MAX_GAMES: return None
    oldest = games[-1]
    if drop != oldest["id"]: return {"id": oldest["id"], "last": oldest["last"], "t": oldest["t"], "n": len(games)}
    delete_chat(oldest["id"])
    return None

@locked
def new_chat(char_id, drop=None):
    ask = room_for(char_id, drop)
    if ask: return {"confirm_drop": ask}
    char = studio_api.char_get(char_id)
    pid = char.get("core_profile") or ("gen_" + studio_api.safe_id(char_id))
    now = time.time()
    ch = {"id": "c" + hashlib.sha1(f"{char_id}{now}".encode()).hexdigest()[:10], "char": char_id, "profile": pid,
          "name": char.get("name", ""), "portrait": char.get("portrait"), "player": studio_api.cfg().get("active_player", ""),
          "created": now, "seen": now, "initiative": {"on": False, "freq": "sometimes"}, "messages": []}
    ch["texting"] = _is_texting(ch)
    if char.get("first_mes"):
        user = (studio_api.player_get(ch["player"]) or {}).get("name", "")
        ch["messages"].append({"role": "her", "blocks": text_to_blocks(macros(char["first_mes"], ch["name"], user)), "t": now})
    _save(ch)
    return ch


# ---------------------------------------------------------------- the core
def _core_url(path):
    return f"http://127.0.0.1:{studio_api.cfg().get('port', 5005)}{path}"

def _post(path, body, timeout):
    req = urllib.request.Request(_core_url(path), json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 {"Content-Type": "application/json", "X-Thymos-Key": core_token(studio_api.KRP)})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try: msg = json.loads(e.read()).get("error")
        except Exception: msg = None
        msg = msg.get("message") if isinstance(msg, dict) else msg
        raise RuntimeError(msg or f"ядро ответило {e.code}") from None

def _core(body):
    """One turn from the core: her reply as text."""
    return _post("/v1/chat/completions", body, 240)["choices"][0]["message"]["content"]

def _initiate(body):
    return _post("/thymos/initiate", body, 240)

def _system(ch, recent):
    try: char = studio_api.char_get(ch["char"])
    except Exception: char = {}
    return system_text(char, studio_api.player_get(ch.get("player")) or {}, recent)

def _history(ch, upto=None):
    ms = ch["messages"][:upto]
    msgs = [{"role": "system", "content": _system(ch, [_plain(m) for m in ms[-6:]])}]
    for m in ms:
        msgs.append({"role": "assistant" if m["role"] == "her" else "user", "content": blocks_to_text(m["blocks"])})
    return msgs

def _body(ch, msgs):
    return {"model": "thymos", "stream": False, "messages": msgs, "thymos": {"chat": ch["id"], "profile": ch["profile"]}}

def _her_msgs(ch, text, now):
    if _is_texting(ch):
        parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        return [{"role": "her", "blocks": [{"k": "say", "t": p.replace("*", "").strip()}], "t": now} for p in parts if p.replace("*", "").strip()]
    return [{"role": "her", "blocks": text_to_blocks(text), "t": now}]

def _reply(ch):
    """Ask the core for her reply to the last player message; on failure the player's message stays, marked."""
    last = ch["messages"][-1]
    try:
        text = _core(_body(ch, _history(ch)))
    except Exception as e:
        last["error"] = str(e) or type(e).__name__
        _save(ch); return ch
    last.pop("error", None)
    now = time.time()
    ch["messages"] += _her_msgs(ch, text, now)
    ch["seen"] = now
    _save(ch); return ch

RESEND_S = 120

def _resent(ch, blocks):
    """The same turn again right after she answered it: the phone hid her reply (the app was in the background), the
    player thought it was lost and sent it again. The answered turn stands; the copy is not a new turn."""
    i = _last_user(ch)
    if i < 0 or ch["messages"][i]["blocks"] != blocks: return False
    after = ch["messages"][i + 1:]
    return bool(after) and all(m["role"] == "her" for m in after) and time.time() - after[0].get("t", 0) < RESEND_S

@locked
def send(cid, blocks):
    ch = get_chat(cid)
    blocks = [{"k": "act" if b.get("k") == "act" else "say", "t": str(b.get("t") or "").strip()} for b in blocks or []]
    blocks = [b for b in blocks if b["t"]]
    if not blocks: raise ValueError("пустой ход")
    if _resent(ch, blocks): return ch
    ch["messages"].append({"role": "user", "blocks": blocks, "t": time.time()})
    _save(ch)
    return _reply(ch)

@locked
def retry(cid):
    ch = get_chat(cid)
    if not ch["messages"] or ch["messages"][-1]["role"] != "user": raise ValueError("нечего повторять")
    return _reply(ch)

def _last_user(ch):
    return max((i for i, m in enumerate(ch["messages"]) if m["role"] == "user"), default=-1)

@locked
def swipe(cid):
    """Another reply to the player's last message: her messages after it (initiatives too) are replaced."""
    ch = get_chat(cid)
    i = _last_user(ch)
    if i < 0: raise ValueError("нет хода игрока")
    old = _reply_text(ch, i)
    alts = next((m.get("alts", []) for m in ch["messages"][i + 1:] if m.get("alts")), [])
    tail = ch["messages"][i + 1:]
    ch["messages"] = ch["messages"][:i + 1]
    ch = _reply(ch)
    if ch["messages"][-1]["role"] != "her":          # the core failed: her reply stays as it was
        err = ch["messages"][i].pop("error", "ядро не ответило")
        ch["messages"] += tail
        _save(ch)
        raise RuntimeError(err)
    if old:
        first = ch["messages"][i + 1]
        first["alts"] = (alts + [old])[-10:]
        _save(ch)
    return ch

def _reply_text(ch, i):
    """Her reply after the player's message i, as the core's text (*actions* kept), for alts."""
    return "\n\n".join(blocks_to_text(m["blocks"]) for m in ch["messages"][i + 1:])

@locked
def pick_alt(cid, n):
    """Bring back an earlier variant of her last reply (no core call); the current one goes to alts in its place."""
    ch = get_chat(cid)
    i = _last_user(ch)
    tail = ch["messages"][i + 1:]
    alts = next((m.get("alts", []) for m in tail if m.get("alts")), [])
    if i < 0 or not (0 <= n < len(alts)): raise ValueError("нет такого варианта")
    chosen = alts[n]
    new = _her_msgs(ch, chosen, tail[0].get("t", time.time()))
    if not new: raise ValueError("пустой вариант")
    new[0]["alts"] = alts[:n] + [_reply_text(ch, i)] + alts[n + 1:]
    ch["messages"] = ch["messages"][:i + 1] + new
    _save(ch); return ch

@locked
def edit(cid, idx, blocks):
    """The player rewrites his message idx: everything after it goes, she answers again."""
    ch = get_chat(cid)
    if not (0 <= idx < len(ch["messages"])) or ch["messages"][idx]["role"] != "user": raise ValueError("это не твоё сообщение")
    ch["messages"] = ch["messages"][:idx]
    _save(ch)
    return send(cid, blocks)

@locked
def delete(cid, idx):
    ch = get_chat(cid)
    if 0 <= idx < len(ch["messages"]): del ch["messages"][idx]
    _save(ch); return ch

@locked
def delete_chat(cid):
    try: os.remove(_path(cid))
    except FileNotFoundError: pass
    return {"ok": True}

@locked
def set_initiative(cid, on, freq):
    ch = get_chat(cid)
    ch["initiative"] = {"on": bool(on), "freq": freq if freq in FREQS else "sometimes"}
    _save(ch); return ch


# ---------------------------------------------------------------- «she writes first» (texting games): a Studio poll
def app_settings():
    """App-wide settings in studio/config.local.json: quiet hours [from, to) of the player's day, text in notifications."""
    try:
        with open(os.path.join(ROOT, "config.local.json"), encoding="utf-8") as f: c = json.load(f)
    except Exception: c = {}
    q = c.get("quiet") if isinstance(c.get("quiet"), list) and len(c.get("quiet")) == 2 else [23, 9]
    return {"quiet": [int(q[0]) % 24, int(q[1]) % 24], "push_text": bool(c.get("push_text", False))}

@locked
def initiative_tick(now):
    """Ask the core, for every texting chat with «пишет первой» on, whether she writes now. The core decides
    (core/initiative.py). -> [(chat, text)] for the ones she wrote to."""
    out = []
    if not os.path.isdir(CHATS): return out
    lt = time.localtime(now)
    for fn in sorted(os.listdir(CHATS)):
        if not fn.endswith(".json"): continue
        try: ch = get_chat(fn[:-5])
        except Exception: continue
        if not (ch.get("initiative") or {}).get("on") or not ch.get("messages") or not _is_texting(ch): continue
        ms = ch["messages"]
        if ms[-1]["role"] == "user": continue          # his message is still waiting for her reply (or failed: «повторить»)
        lp = max((m.get("t", 0) for m in ms if m["role"] == "user"), default=0.0)
        rules = {"freq": ch["initiative"].get("freq", "sometimes"), "quiet": app_settings()["quiet"],
                 "hour": lt.tm_hour + lt.tm_min / 60, "day": time.strftime("%Y-%m-%d", lt),
                 "last_player": lp, "last_any": max(m.get("t", 0) for m in ms),
                 "last_init": max((m.get("t", 0) for m in ms if m.get("init") and m.get("t", 0) > lp), default=0)}
        body = _body(ch, _history(ch)); body["thymos"]["rules"] = rules
        try: res = _initiate(body)
        except Exception as e:
            print("initiative:", ch["id"], e); continue
        text = (res or {}).get("text")
        if not text: continue
        ch = get_chat(ch["id"])                        # the player may have written meanwhile: append to the fresh file
        new = _her_msgs(ch, text, now)
        for m in new: m["init"] = True
        ch["messages"] += new
        _save(ch)
        out.append((ch, text))
    return out
