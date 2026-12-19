# Thymos core: an OpenAI-compatible endpoint for the chat app (or any client) that puts the ENGINE between the player and the voice model.
#   chat --(OpenAI chat request: card + history)--> this proxy
#        -> sensor (local model via Ollama) measures the player's last message
#        -> engine decides: mode, mask, what she noticed, what she may disclose, requests yes/no, silence, leaving
#        -> her day (life.py): what she is doing now, her goals, small events she may tell
#        -> voice (DeepSeek, any OpenAI-compatible API) only finds the words, under the verdict; validator + retries + surgery
#        -> memory (memory.py): a rolling summary for long chats; every few turns the keeper writes what she will remember
#        -> the player's photos are described once (vision); she sends none (no image generation in this build)
#   <- OpenAI response (stream or not)
# Run:  Studio starts it (studio/ui.py). It listens on 127.0.0.1:5005 only: the chat app in Studio is its client
#       (model "thymos", key: anything).
import json, os, re, sys, time, types, hashlib, hmac, secrets, threading, random, copy, datetime, traceback, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import engine as K
import prompts as P      # every text a model reads
import memory as MEM
import life as LIFE
import diary as DIARY
import ev2mem as EV2M     # long memory (bench-tested 2026-12-16)
import initiative as INIT  # «she writes first» rules (texting games)
from shared import read_json, write_json, chat_completion, chat_json, json_in, char_utc, strip_meta

_CFG_FP = os.path.join(HERE, "config.json")
if not os.path.exists(_CFG_FP):                      # first run: start from the example
    import shutil; shutil.copy(os.path.join(HERE, "config.example.json"), _CFG_FP)
CFG = json.load(open(_CFG_FP, encoding="utf-8"))
CHATS = os.path.join(HERE, "chats"); os.makedirs(CHATS, exist_ok=True)
LOCK = threading.Lock()                     # the core uses module-level settings: one turn at a time
ORIG_SCENE = K.amy_scene
ORIG_ROUTINE = list(K.ROUTINE)

def log(*a):
    print(datetime.datetime.now().strftime("%H:%M:%S"), *a, flush=True)

# ------------------------------------------------------------------ players
# Who plays: players/<id>.json = {id, name, about, look}. A chat keeps the player it was started with;
# new chats take the active one (config.json "active_player", re-read every turn so Studio can switch it live).
PLAYERS = os.path.join(HERE, "players"); os.makedirs(PLAYERS, exist_ok=True)

def active_player_id():
    return (read_json(_CFG_FP) or CFG).get("active_player", "")

def load_player(pid):
    fp = os.path.join(PLAYERS, "".join(ch for ch in str(pid or "") if ch.isalnum() or ch in "_-") + ".json")
    if pid and os.path.exists(fp):
        pl = read_json(fp)
        return {"id": pl.get("id", pid), "name": (pl.get("name") or "").strip() or "Собеседник", "about": (pl.get("about") or "").strip()}
    return {"id": "", "name": CFG.get("user_name", "Собеседник"), "about": ""}

# ------------------------------------------------------------------ profiles
def load_profiles():
    ps = {}
    for f in os.listdir(os.path.join(HERE, "profiles")):
        if f.endswith(".json"):
            p = read_json(os.path.join(HERE, "profiles", f)); ps[p["id"]] = p
    return ps

def pick_profile(system_text, profiles, greeting=""):
    """The character of this card: a phrase of the card (profile "match"), or, for a character made in Studio, its preset
    (a client may send only the preset as the system prompt, without the card text that holds her full name), or her
    greeting (the first message of the chat: it is there whatever preset the player chose)."""
    for p in profiles.values():
        if p["id"] != "default" and any(m and m in system_text for m in p.get("match", [])):
            return p
    for p in profiles.values():
        if p["id"] != "default" and preset_sent(p, system_text):
            return p
    for p in profiles.values():
        if p["id"] != "default" and greeting and placed(p.get("greeting"), greeting, 40, 100):
            return p
    return profiles["default"]

def _flat(t):
    return re.sub(r"\s+", " ", t or "").strip().lower()

def placed(template, text, min_len, probe):
    """Is the template in the text? The client fills in {{user}}/{{char}}, so a long stretch of the template between
    placeholders is looked for, not the template as written."""
    parts = [x.strip() for x in re.split(r"\{\{\w+\}\}", _flat(template)) if len(x.strip()) >= min_len]
    return bool(parts) and parts[0][:probe] in _flat(text)

def preset_sent(p, system_text):
    """Is the profile's preset in the system prompt?"""
    return placed(p.get("preset"), system_text, 60, 120)

def profile_start(p):
    """The relationship a new game starts from: the profile's own numbers, else its preset, else strangers."""
    rel = K.RELATIONS.get(p.get("relation") or "strangers", K.RELATIONS["strangers"])
    return dict(rel, **{k: v for k, v in (p.get("start") or {}).items() if k in ("days", "trust", "warmth", "playful")})

def apply_profile(p):
    K.GENOME.clear(); K.GENOME.update(p["genome"])
    K.DISC_TEXT.update(p["disclosure"])
    K.DEEP = re.compile(p["deep_regex"]) if p.get("deep_regex") else re.compile(r"(?!x)x")
    K.TOPICS = {k: re.compile(v) for k, v in p.get("topics", {}).items()}
    K.EXTRACTOR = CFG["sensor_model"]
    K.NAMES = {w for w in re.findall(r"[а-яё]+", (p.get("char_name") or "").lower())}
    K.APOLOGIZES = bool(p.get("apologizes"))        # a timid character says «простите» even when she was the one hurt
    # her body (fatigue, cold, hunger, pain, fear): live scenes only; profile "body": {stamina, cold_sensitivity, fears}
    K.BODY = K.body_profile(p.get("body") if isinstance(p.get("body"), dict) else None)         if is_scene(p) and CFG.get("body", True) and p.get("body") is not False else None
    tz = char_utc(p)
    def clock(s):                                   # real time in HER time zone: her day, sleep and work hours
        now = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=tz)
        return now.hour + now.minute / 60.0, now.toordinal()
    K.amy_clock = clock
    # in a live scene the scene itself says where she is and what she does: her daily routine would contradict it
    K.amy_scene = ORIG_SCENE if (p.get("routine") and not is_scene(p)) else (lambda s: None)
    K.ROUTINE = [(a, b, [tuple(x) for x in opts]) for a, b, opts in p["routine_table"]] if p.get("routine_table") else ORIG_ROUTINE

# ------------------------------------------------------------------ the voice model
VOICE_DEFAULTS = {"plan": False, "thinking": True, "temperature": None}

def voice_options(req):
    """How her voice writes: config "voice" (plan before writing, DeepSeek's thinking mode, temperature), a request's
    "thymos": {"voice": {...}} over it. Thinking on is DeepSeek's default; there the temperature has no effect."""
    o = dict(VOICE_DEFAULTS, **(CFG.get("voice") or {}))
    o.update((req.get("thymos") or {}).get("voice") or {})
    return o

def voice_body(o):
    """What these options add to the voice request."""
    if o.get("thinking", True): return {}
    return {"thinking": {"type": "disabled"}, **({"temperature": o["temperature"]} if o.get("temperature") is not None else {})}

def call_voice(messages, max_tokens=None, temperature=None, timeout=180, up=None, extra=None):
    up = up or CFG["upstream"]
    body = {"model": up["model"], "temperature": up["temperature"] if temperature is None else temperature,
            "max_tokens": max_tokens or up["max_tokens"],
            "response_format": {"type": "json_object"}, "messages": messages}
    body.update(extra or {})
    # A broken answer is almost always a cut-off one (the model hit max_tokens mid-JSON): ask again with more room.
    # Raw JSON is never passed on as her words; the raw text goes to chats/bad_json.log.
    txt, out = "", {}
    for attempt in range(3):
        out = chat_completion(up, body, timeout)
        ch = out["choices"][0]
        txt = ch["message"]["content"] or ""
        if not txt.lstrip().startswith("{") and "{" not in txt:
            return {"messages": [txt], "action": ""}, out.get("usage", {})      # plain text, no JSON at all
        try:
            return json_in(txt), out.get("usage", {})
        except ValueError as e:
            try:
                open(os.path.join(CHATS, "bad_json.log"), "a", encoding="utf-8").write(json.dumps(
                    {"t": datetime.datetime.now().isoformat(timespec="seconds"), "model": up["model"], "error": str(e),
                     "finish": ch.get("finish_reason"), "raw": txt}, ensure_ascii=False) + "\n")
            except Exception: pass
            log(f"voice: broken JSON ({e}; finish={ch.get('finish_reason')}), asking again")
            if ch.get("finish_reason") == "length": body["max_tokens"] = int(body["max_tokens"] * 1.5)
            body["temperature"] = max(0.3, body["temperature"] - 0.2)
    salvaged = salvage_reply(txt)
    if salvaged: return salvaged, out.get("usage", {})
    raise ValueError("голос трижды вернул битый JSON")

def salvage_reply(txt):
    """Last resort for a cut-off answer: keep the lines that were written out completely."""
    s = r'"((?:[^"\\]|\\.)*)"'
    grab = lambda key: [json.loads('"' + v + '"') for v in re.findall(r'"' + key + r'"\s*:\s*' + s, txt)]
    speech, actions = grab("speech"), grab("action")
    msgs, at = [], re.search(r'"messages"\s*:\s*\[', txt)
    if at:                                            # complete strings inside the messages list, up to its end or the cut
        part = txt[at.end():].split("]", 1)[0]
        msgs = [json.loads('"' + v + '"') for v in re.findall(s, part)]
    if '"beats"' in txt and (speech or actions):
        n = max(len(speech), len(actions))
        beats = [{"action": actions[i] if i < len(actions) else "", "speech": speech[i] if i < len(speech) else ""} for i in range(n)]
        return {"beats": beats}
    if msgs: return {"messages": msgs, "action": (actions or [""])[0]}
    return None


JUDGE_DEEP = {"type": "object", "properties": {"reveals_deep": {"type": "boolean"}}, "required": ["reveals_deep"]}

def judge_deep(deep_text, msgs):
    """Semantic check: does the reply already reveal the DEEP layer (secrets, old wounds) the core has not unlocked yet?"""
    body = {"model": CFG["sensor_model"], "stream": False, "think": False, "format": JUDGE_DEEP,
            "options": {"temperature": 0, "seed": 11, "num_thread": 8, "num_ctx": 2048},
            "messages": [{"role": "system", "content": P.DEEP_SYSTEM},
                         {"role": "user", "content": P.DEEP_USER.format(deep=deep_text, reply=" / ".join(msgs))}]}
    return json.loads(K.ask_model(body, 120)).get("reveals_deep", False)

def real_names(t, user, char):
    """The engine still speaks of «Мия» (the player) and «Эми» (the character), from the first stand: show real names."""
    return t.replace("Мии", user).replace("Мия", user).replace("Эми", char)

def life_on(p):
    """Her own day (life.py): texting games only (a live scene sets its own time and place); profile "life": false turns it off."""
    return bool(p.get("life", True)) and not is_scene(p)

def life_call(messages, **kw):
    return call_voice(messages, up=CFG.get("life") or CFG["upstream"], **kw)

def scene_silence(v):
    """A silent verdict in a live scene becomes one wordless beat. -> True when the voice should still write."""
    if v.get("mode") != "silent" or not v.get("scene"): return False
    v["mode_ru"], v["n_msgs"] = P.SILENT_SCENE, 1
    return True

def body_lines(v, user):
    """Her body this turn (engine.body_step), in words: a state line, and what she does about it when it is strong."""
    b = v.get("body")
    if not b: return []
    st = []
    if b["fatigue"] >= K.BODY_SPENT: st.append(P.BODY_SPENT_WORD)
    elif b["fatigue"] >= K.BODY_TIRED: st.append(P.BODY_TIRED)
    if b["hunger"] > 0.6: st.append(P.BODY_HUNGRY)
    if b["cold"] > 0.7: st.append(P.BODY_FROZEN)
    elif b["cold"] > 0.35: st.append(P.BODY_COLD)
    if b["pain"] > 0.6: st.append(P.BODY_PAIN_BAD)
    elif b["pain"] > 0.25: st.append(P.BODY_PAIN)
    what = b.get("fear_of") or ""
    if b["fear"] > 0.7: st.append(P.BODY_TERRIFIED.format(what=what) if what else P.BODY_TERRIFIED_PLAIN)
    elif b["fear"] > 0.4: st.append(P.BODY_SCARED.format(what=what) if what else P.BODY_SCARED_PLAIN)
    out = [(P.D_BODY_USED if b.get("held", 1) >= 3 else P.D_BODY).format(state=", ".join(st))] if st else []
    if b["fatigue"] >= K.BODY_SPENT: out.append(P.D_BODY_SPENT)
    if b["fear"] > 0.55: out.append((P.D_BODY_SEEK if b.get("seek") else P.D_BODY_ALONE).format(user=user))
    return out

BODY_KEYS = ("minutes", "activity", "dark", "cold", "danger", "tight", "crowd", "injury", "warm", "ate", "relief", "fear_of")

def read_body(her, move, user, char):
    """The voice model reads what this move of the scene does to her body (minutes, effort, dark, cold, danger...)."""
    out = chat_json(CFG["upstream"], [{"role": "system", "content": P.BODY_SYSTEM.format(char=char, user=user)},
                                      {"role": "user", "content": P.BODY_USER.format(char=char, user=user, her=her[-1500:] or P.EMPTY,
                                                                                     move=move[-1500:])}],
                    400, 0.0, 60, extra={"thinking": {"type": "disabled"}}, log=log)
    return {k: out[k] for k in BODY_KEYS if k in out}

def body_reader(conv, idx, user, char):
    """Starts the body reading next to the sensor (both read the same move); returns a function that waits for it."""
    if K.BODY is None: return None
    her = conv[idx - 1]["content"] if idx and conv[idx - 1]["role"] == "assistant" else ""
    box = {}
    def run():
        try: box["b"] = read_body(her, conv[idx]["content"], user, char)
        except Exception as e: log(f"body: no reading ({e})")
    th = threading.Thread(target=run, daemon=True); th.start()
    def result():
        th.join(90)
        return box.get("b", {})
    return result

def directive(p, s, v, user, char, retry_note="", about="", life=None, inner=None):
    """The core's verdict, in words the voice must follow. Internal labels Мия/Эми are rendered as real names."""
    def nm(t): return real_names(t, user, char)
    feel = []
    if s["irritation"] > 0.4: feel.append(P.FEEL_IRRITATION)
    if s["anxiety"] > 0.45: feel.append(P.FEEL_ANXIETY)
    if s["warmth"] > 0.5: feel.append(P.FEEL_WARMTH)
    if s["playful"] > 0.5: feel.append(P.FEEL_PLAYFUL)
    if s["trust_neg"] > 0.3: feel.append(P.FEEL_WARY)
    own = [h["text"] for h in s["history"] if h["who"] == "Эми"][-4:]
    sc = K.amy_scene(s)
    lines = [P.D_HEADER.format(char=char),
             P.D_MODE.format(mode=v["mode_ru"]),
             P.D_DISCLOSURE.format(disclosure=v["disclosure"]),
             # how she hides is the core's choice for this turn (engine.mask_form); profile "mask_ru" only for an old verdict
             ((P.D_MASK_QUIET if v.get("mask_form") in (P.MASK_QUIET, P.MASK_LEGIT) else P.D_MASK_FORM).format(form=v["mask_form"])
              if v.get("mask_form") else (p.get("mask_ru") or P.D_MASK_ON))
             if v["mask"] else P.D_MASK_OFF,
             P.D_INSIDE.format(feel=", ".join(feel) or P.FEEL_EVEN),
             (P.D_VOLUME_SCENE.format(volume=scene_volume(v)) if is_scene(p) else
              P.D_VOLUME.format(n=v["n_msgs"], unit=P.UNIT_MESSAGES if p.get("messenger_style") else P.UNIT_PARAGRAPHS, length=v["length"]))]
    if v.get("noticed"): lines.append(P.D_NOTICED.format(noticed=nm("; ".join(v["noticed"]))))
    if v.get("request"):
        r = v["request"]
        lines.append(P.D_REQUEST.format(what=r["ru"], answer=(
            P.D_REQUEST_OK if r["granted"] else
            P.D_REQUEST_NO.format(why=", ".join(r["why"])) + (P.D_REQUEST_NO_SOFT if v["mode"] in ("warm_open", "flirt_tease") else ""))))
    if not_ready_line(v): lines.append(P.D_NOT_READY)
    ease = ease_line(p, v, user)
    if ease: lines.append(ease)
    if v["mode"] == "end_conversation": lines.append(P.D_LAST)
    if sc: lines.append(P.D_NOW.format(
        time=sc["time"], weekday=P.D_NOW_WEEKDAY.format(weekday=sc["weekday"]) if sc.get("weekday") else "",
        activity=sc["activity"], place=sc["place"],
        extra=P.D_NOW_WOKE if sc.get("asleep") else (P.D_NOW_AIM.format(aim=sc["aim"]) if sc.get("aim") else ""),
        background=P.D_NOW_BACKGROUND if sc.get("weekday") else ""))
    lines += life or []
    lines += inner or []
    scene = is_scene(p)
    if p.get("canon"): lines.append(P.D_CANON.format(canon=canon_text(p["canon"])))
    if about: lines.append(P.D_ABOUT.format(user=user, about=about))
    rel = p.get("relation") or "strangers"
    if rel != "strangers" and rel in K.RELATIONS:
        lines.append(P.D_RELATION.format(rel=K.RELATIONS[rel]["ru"]))
    if not p.get("nsfw"):                           # the 18+ switch in Studio; with it on, only the core's intimacy gate decides
        lines.append(P.D_NO_18)
    # live scene: style, length and narration rules come from the player's own preset and card.
    # The core passes ONLY its verdict; pasting her old replies or style orders here made the voice repeat itself.
    if own and not scene:
        lines.append(P.D_NO_REPEAT.format(own=" | ".join(own)))
    told_self = list(dict.fromkeys(s.get("amy_told", []) + s.get("self_told", [])[-8:]))
    if told_self: lines.append(P.D_TOLD_SELF.format(told="; ".join(told_self)))
    # style (length of phrases, gestures, apologies) is the preset's and the card's: a blind test on 2026-11-16 found
    # the style orders added here no better than none, and every one narrows what the voice can write
    if v.get("hold_q"): lines.append(P.D_HOLD_Q)
    lines.append(P.D_TAIL.format(no_apology="" if p.get("apologizes") else P.D_TAIL_NO_APOLOGY,
                                 no_same_start="" if scene else P.D_TAIL_NO_SAME_START))
    if retry_note: lines.append(retry_note.strip())
    lines.append(scene_format(p, v) if scene else messenger_format(p, v, life))
    return "\n".join(lines)


OLD_CANON_HEAD, OLD_CANON_TAIL = "КАНОН (не противоречь и не добавляй нового сверх этого): ", ". Чего нет в каноне — не выдумывай, уклоняйся."

def canon_text(c):
    """A profile canon made before 2026-12-17 ends in «не выдумывай, уклоняйся»: that made her answer «не помню» to
    «давно не ела мяса?». It is rendered with today's wording: the canon fixes her past, the moment is hers."""
    if c.startswith(OLD_CANON_HEAD) and c.endswith(OLD_CANON_TAIL):
        return P.PROFILE_CANON.format(facts=c[len(OLD_CANON_HEAD):-len(OLD_CANON_TAIL)])
    return c

def not_ready_line(v):
    """«Не готова к близости» only with flirt in the air: on every warm turn it put sex into a survival scene."""
    return not v.get("intimacy_ready", True) and v["mode"] in ("warm_open", "flirt_tease") and v.get("flirty", True)

def ease_line(p, v, user):
    """How much of her apologising-for-herself is left with him: none of this line for a stranger."""
    if not p.get("apologizes"): return None
    return next((t.format(user=user) for lim, t in P.EASE_TRUST if v.get("trust", 0) >= lim), None)

def memory_lines(ev2):
    """What she recalled this turn, and the rule to stay within it. No recall this turn — no rule: «не помнишь — так и
    скажи» on a turn that never asked her memory turned small talk into «не помню»."""
    return list(ev2) + [EV2M.VOICE_RULE] if ev2 else []

def scene_verdict(v, p, last):
    """A live scene: with no question in his move there is nothing to dodge, so the mask only keeps her feelings in.
    A dodge form («сама переводит разговор») with no question made her ask about something else."""
    if is_scene(p):
        v["scene"] = True
        if not v.get("asks", "?" in last):            # the core's own reading; an old verdict without it: the question mark
            v["mask_probe"] = False
            if v.get("mask_form") and v["mask_form"] != P.MASK_LEGIT: v["mask_form"] = P.MASK_QUIET
    own_words = (p.get("mode_ru") or {}).get(v["mode"])     # profile "mode_ru": a register in this character's own manner
    if v["mode"] == "joke_deflect" and v.get("mask_form") in (P.MASK_QUIET, P.MASK_LEGIT): v["mode_ru"] = P.MODE_DEFLECT_QUIET
    elif own_words: v["mode_ru"] = own_words

def plan_parts(v):
    return dict(think=P.THINK, think_note=P.THINK_NOTE) if v.get("plan") else dict(think="", think_note="")

def scene_format(p, v):
    return P.SCENE_FORMAT.format(**plan_parts(v))


def messenger_format(p, v, life):
    act = P.MSG_ACT_ON if (p.get("show_actions") or p.get("routine")) and not p.get("messenger_style") else P.MSG_ACT_OFF
    told = P.MSG_TOLD if any("told" in x for x in life or []) else ""
    style = (P.MSG_STYLE_PLAIN if v["mode"] in K.NO_EMOJI_MODES else P.MSG_STYLE_EMOJI) if p.get("messenger_style") else ""
    return P.MESSENGER_FORMAT.format(act=act, told=told, style=style, **plan_parts(v))

PHOTO_MD = re.compile(r"!\[фото: ([^\]]*)\]\([^)]*\)")

def beats_to_messages(reply, quotes=None):
    """Scene format: the voice returns beats {action, speech}; the code, not the model, puts *actions* in asterisks
    and wraps speech the way the card does («…» or "…")."""
    beats = reply.get("beats")
    if not isinstance(beats, list): return reply
    msgs = []
    for b in beats:
        if not isinstance(b, dict): continue
        a = re.sub(r"^[\s*_]+|[\s*_]+$", "", str(b.get("action") or ""))
        s = str(b.get("speech") or "").strip().strip('"«»“”').strip()
        if s and quotes: s = quotes[0] + s + quotes[1]
        para = (f"*{a}*" if a else "") + ((" " if a else "") + s if s else "")
        if para: msgs.append(para)
    reply["messages"] = msgs; reply["action"] = ""
    return reply

def is_scene(p):
    """Live scene (actions in *asterisks*), as opposed to a messenger chat."""
    return bool(p.get("show_actions")) and not p.get("messenger_style")

def scene_volume(v):
    """An UPPER bound, not a quota: a quota made the voice pad replies with the same idea."""
    return _scene_volume(v)

def _scene_volume(v):
    if v["mode"] in ("cold_short", "end_conversation"):
        return P.VOL_SCENE_COLD
    if v["mode"] == "guarded" or v["length"].startswith(P.LEN_SHORT):
        return P.VOL_SCENE_GUARDED
    return P.VOL_SCENE.format(n=min(3, v["n_msgs"] + 1))

def trim_emoji(p, v, reply, prev=""):
    """Emoji are trimmed by code instead of costing a retry: none in a live scene or a cold mood, none right after a reply
    that had one (a person does not smile in every message), otherwise at most one per message."""
    none = is_scene(p) or v.get("mode") in K.NO_EMOJI_MODES or bool(K.EMOJI.search(prev or ""))
    out = []
    for m in reply.get("messages", []):
        m = str(m or "")
        if none: m = K.EMOJI.sub("", m)
        else:
            n = [0]
            def first_only(e):
                n[0] += 1
                return e.group(0) if n[0] == 1 else ""
            m = K.EMOJI.sub(first_only, m)
        out.append(re.sub(r"[ \t]{2,}", " ", m).strip())
    reply["messages"] = out
    return reply

def render(p, reply):
    msgs = [m.strip() for m in reply.get("messages", []) if m and m.strip()]
    if is_scene(p):                       # paragraphs already carry their own *actions*
        fixed = []
        for m in msgs:                    # last line of defence: never send a paragraph with a dangling asterisk
            if m.count("*") % 2:
                m = ("*" + m) if (not m.startswith("*") and m.index("*") > 0 and not re.match(r"^[«\"]", m)) else (m + "*")
            fixed.append(m)
        return "\n\n".join(fixed)
    texting = p.get("messenger_style")             # texting: only her messages, as in a real messenger (no *action* line)
    out = ("*" + reply["action"].strip().strip("*") + "*\n\n") if (p.get("show_actions") and reply.get("action") and not texting) else ""
    return out + "\n\n".join(msgs)


# ------------------------------------------------------------------ auto profiles for unknown cards
GENERATING = set()

def ensure_auto_profile(system_text):
    """Unknown card: build a profile from it in the background (3 readings, median, grounded quotes).
    Until it is ready the chat runs on the default genome; the chat state is kept when the profile appears."""
    key = h(system_text[:3000])
    pid = "auto_" + key
    if os.path.exists(os.path.join(HERE, "profiles", pid + ".json")) or key in GENERATING or len(system_text) < 300:
        return
    GENERATING.add(key)
    def work():
        try:
            import make_profile
            src = os.path.join(CHATS, f"card_{key}.txt")
            open(src, "w", encoding="utf-8").write(system_text)
            log(f"[auto] building profile {pid} from the card ({len(system_text)} chars)...")
            prof, _ = make_profile.generate(src, pid)
            if not prof["match"]:
                prof["match"] = [system_text.strip()[:60]]
            write_json(os.path.join(HERE, "profiles", pid + ".json"), prof, indent=2)
            log(f"[auto] profile {pid} ready: {prof['char_name']} | " + ", ".join(f"{g} {v}" for g, v in prof["genome"].items()))
        except Exception as e:
            log("[auto] profile generation failed:", e)
        finally:
            GENERATING.discard(key)
    threading.Thread(target=work, daemon=True).start()

# ------------------------------------------------------------------ chat state (the client resends the whole history each time)
def h(t): return hashlib.sha1(t.encode("utf-8")).hexdigest()[:16]

def chat_id(p, conv):
    first = next((m["content"] for m in conv if m["role"] == "assistant"), None) or next((m["content"] for m in conv if m["role"] == "user"), "")
    return "chat_" + h(first[:400])

def same_turn(j, old, turns):
    """Is turn j of the request the stored turn j? The first turn also counts as the same when the second one is:
    a client may send the start of a long chat a little differently from request to request (2026-11-15: one game
    with Alisa split in two because only its first key kept changing, though the player edited nothing)."""
    if old[j]["key"] == turns[j][1]: return True
    return j == 0 and len(old) > 1 and len(turns) > 1 and old[1]["key"] == turns[1][1]

def own_chat(cid, c, conv):
    """A new game with the same card has the same greeting, so the same id. If its first move differs from a stored game
    of 3+ turns, it is another game, not an edit: it gets its own file (cid_<first move>). Otherwise the new game would
    overwrite the old one's state and the keeper rollback on its first turn would wipe the old game's memories."""
    turns = turn_keys(conv)
    if not turns: return cid, c
    old = c.get("processed") or []
    if not old or same_turn(0, old, turns) or len(old) < 3:
        if old and old[0]["key"] != turns[0][1]: first_turn_changed(cid, c, conv)
        return cid, c
    alt = cid + "_" + turns[0][1][:8]
    if not os.path.exists(os.path.join(CHATS, alt + ".json")):
        log(f"{cid}: another game with the same greeting -> {alt}")
    return alt, load_chat(alt)

def conv_head(conv):
    return [dict(role=m["role"], start=m["content"][:200], end=m["content"][-200:], n=len(m["content"])) for m in conv[:3]]

def first_turn_changed(cid, c, conv):
    """The first turn's key changed while the rest of the game did not: write down how the start differs, to find why."""
    try:
        open(os.path.join(CHATS, "first_turn_debug.jsonl"), "a", encoding="utf-8").write(json.dumps(dict(
            t=datetime.datetime.now().isoformat(timespec="seconds"), chat=cid, stored=c.get("head"), now=conv_head(conv)),
            ensure_ascii=False) + "\n")
    except Exception: pass

def load_chat(cid):
    return read_json(os.path.join(CHATS, cid + ".json")) or dict(processed=[], state=None, last_time=None)

def save_chat(cid, c):
    write_json(os.path.join(CHATS, cid + ".json"), c)

def content_text(c):
    """Message text; a picture the player attached becomes a line describing it, so the sensor, the core's memory
    and the voice all know what was sent."""
    if not isinstance(c, list): return c or ""
    text = " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type", "text") == "text")
    for x in c:
        if isinstance(x, dict) and x.get("type") == "image_url":
            url = (x.get("image_url") or {}).get("url") if isinstance(x.get("image_url"), dict) else x.get("image_url")
            if url: text += P.HIST_PLAYER_PHOTO.format(desc=describe_image(url))
    return text.strip()

IMG_CACHE = os.path.join(CHATS, "images.json")

def describe_image(url):
    """One vision call per picture (cached by content), so a replayed history costs nothing."""
    key = h(url)
    cache = read_json(IMG_CACHE, {})
    if key in cache: return cache[key]
    up = CFG.get("vision") or CFG["upstream"]        # the voice model may not see pictures: a separate provider for them
    body = {"model": up["model"], "temperature": 0.2, "max_tokens": 250, "messages": [
        {"role": "user", "content": [
            {"type": "text", "text": P.IMAGE_DESCRIBE},
            {"type": "image_url", "image_url": {"url": url}}]}]}
    try:
        desc = chat_completion(up, body, 60)["choices"][0]["message"]["content"].strip().replace("*", "")
    except Exception as e:
        log("image: no description:", e)
        return P.IMAGE_UNSEEN      # not cached: try again next turn
    cache[key] = desc
    write_json(IMG_CACHE, cache)
    return desc

def to_core_history(conv):
    return [{"who": "Мия" if m["role"] == "user" else "Эми", "text": m["content"]} for m in conv]

# ------------------------------------------------------------------ one turn
def read_request(req):
    """The client's request -> (messages as plain text, the system text, the conversation up to the player's last message)."""
    msgs = [dict(role=m["role"], content=content_text(m.get("content"))) for m in req.get("messages", [])]
    for m in msgs:
        if m["role"] == "user":
            m["content"] = strip_meta(m["content"])
        elif m["role"] == "assistant":                  # her sent photos: the model sees what was on them, not a link
            m["content"] = PHOTO_MD.sub(lambda mm: P.HIST_HER_PHOTO.format(desc=mm.group(1)), m["content"])
    system_text = "\n\n".join(m["content"] for m in msgs if m["role"] == "system")
    conv = [m for m in msgs if m["role"] in ("user", "assistant")]
    while conv and conv[-1]["role"] == "assistant":        # "continue"/swipe with a trailing bot message: answer the last user turn again
        conv = conv[:-1]
    if not conv:
        raise ValueError("no user message")
    return msgs, system_text, conv

def keep_card(cid, system_text):
    """The card as the client sent it."""
    try:
        sp = os.path.join(CHATS, cid + ".system.txt")
        if system_text and (not os.path.exists(sp) or os.path.getsize(sp) != len(system_text.encode("utf-8"))):
            open(sp, "w", encoding="utf-8").write(system_text)
    except Exception:
        pass

def her_day(cid, p, conv, user, system_text, chatting=False):
    """Her own day for this turn (life.py; generated once per her day): (life file, what is true for her now) or ({}, None)."""
    if not life_on(p): return {}, None
    ctx = dict(tz=char_utc(p), user=user, card=p.get("bio") or system_text, summary=MEM.last_summary(cid),
               her_recent=[m["content"] for m in conv if m["role"] == "assistant"][-8:])
    L = LIFE.ensure_day(cid, p, ctx, life_call, log, background=CFG.get("background_day", True))   # a new day: written in the background
    vw = LIFE.view(L, ctx["tz"])
    if chatting: vw = LIFE.awake(vw)                # «woke up from the notification» only after a pause, not every reply
    if vw: K.amy_scene = lambda s, vw=vw: vw            # replaces the fixed routine for this turn
    return L, vw

def turn_keys(conv):
    """The player's turns in this request: (index in conv, key = his message + the end of the reply it answered)."""
    turns, prev_bot = [], ""
    for i, m in enumerate(conv):
        if m["role"] == "assistant": prev_bot = m["content"]
        else: turns.append((i, h(prev_bot[-300:] + "||" + m["content"])))
    return turns

def replay(c, p, conv, user, char, mem_bias, day_mood, now):
    """The client resends the whole history: run the engine from the first turn the core has not seen in this form (a new
    message, or a swipe/edit that changed an old one) to the last. Returns (processed turns, state, last verdict, replayed)."""
    turns, old = turn_keys(conv), c["processed"]
    k = 0
    while k < min(len(old), len(turns)) and same_turn(k, old, turns): k += 1
    if k == len(turns): k -= 1                              # same last message again = regenerate: redo the last turn
    start = profile_start(p)
    state = copy.deepcopy(old[k]["before"]) if k < len(old) else (c["state"] if (k == len(old) and c["state"]) else K.fresh_state(start))
    if k == 0: state = K.fresh_state(start)
    old_by_key = {e["key"]: e for e in old}
    processed, v = old[:k], None
    for j in range(k, len(turns)):
        idx, key = turns[j]
        known = old_by_key.get(key)
        if known: gap = known["gap"]
        elif j == len(turns) - 1 and c.get("last_time"): gap = min(CFG["max_gap_h"], (now - c["last_time"]) / 3600.0)
        else: gap = 0.05
        state["history"] = to_core_history(conv[:idx])
        fb = processed[-1].get("fb") if processed else None   # her previous reply, by her own account (feedback_of)
        if fb: K.feedback(state, fb)
        if known: x = known["x"]
        else:
            body = body_reader(conv, idx, user, char)          # a live scene: what the move does to her body, in parallel
            x = K.extract(state["history"], [conv[idx]["content"]], actor=user, target=char, medium=p.get("medium"),
                          her_question=(fb or {}).get("asked", ""))
            if body: x["body"] = body()
            # a live scene runs on the story's clock: «до заката 12 часов» is half a day of acquaintance, and two real
            # days between sessions are no time at all. Real time made one game a whole night and a day long for the
            # story but under five hours for the core: trust stood at its first-evening cap (0.36) for 80 moves.
            if is_scene(p) and x.get("body"):
                gap = max(0.02, min(24.0, K._f(x["body"], "minutes", 0, 1440) / 60.0))
        if x.get("checks") != K.CHECKS: x = K.check_request(dict(x), [conv[idx]["content"]])   # a reading stored before these checks
        state["mem_warm"], state["mem_hurt"] = mem_bias
        state["day_mood"] = day_mood
        before = copy.deepcopy(state)
        state["turn"] = state.get("turn", 0) + 1
        v = dict(mode="end_conversation", ended_already=True) if state.get("ended") else K.core_step(state, dict(x), gap, random.Random(1000 + j))
        before["history"] = []                              # history is always rebuilt from the client
        processed.append(dict(key=key, gap=gap, x=x, before=before, mode=v["mode"], fb=(known or {}).get("fb")))
        state["history"] = to_core_history(conv[:idx + 1])
    return processed, state, v, len(turns) - k

def card_quotes(conv):
    """How the card quotes speech in a scene: «…», "…" or not at all (taken from her greeting)."""
    greet = next((m["content"] for m in conv if m["role"] == "assistant"), "")
    return ("«", "»") if "«" in greet else (('"', '"') if re.search(r'"[^"\n]{3,}"', greet) else None)

def speak(t):
    """The voice for the last turn: card + summary + recent messages + the verdict. Checked by the validator and asked
    again up to 3 times; if it still breaks the verdict, surgery cuts the offending part.
    Returns (reply, usage, errors, tries, rejected attempts, the day's events she was offered to tell)."""
    # the reply does not wait for a new summary (a voice-model call every 10 messages): it is written in the background
    summary, recent = MEM.compact(t.cid, t.conv, call_voice, t.user, t.char, log, background=CFG.get("background_summary", True))
    base = [m for m in t.msgs if m["role"] == "system"] + \
           ([{"role": "system", "content": P.SUMMARY_HEADER.format(summary=summary)}]
            if summary else []) + recent
    told = t.state.get("life_told", [])
    offered = LIFE.offer(t.vw, told, t.v["mode"])
    life = LIFE.lines(t.vw, told, offered)
    quotes = card_quotes(t.conv)
    p, v, state = t.p, t.v, t.state
    thought = DIARY.last_thought(t.cid, len(t.processed)) if CFG.get("diary", True) else ""
    tics = K.tics(K.her_recent(state), is_scene(p))[:8]       # told BEFORE the voice writes, not after a rejected try
    inner = ([P.D_DIARY.format(thought=thought)] if thought else []) + body_lines(v, t.user) + memory_lines(t.ev2 or []) + \
            ([P.D_AVOID_TICS.format(list="», «".join(tics))] if tics else [])
    note, errs, tries, rejected, reply, usage = "", [], 0, [], {}, {}
    last_ok = None                                   # the last non-empty reply: an empty one is never sent (bench fix)
    while tries < 3 or (tries == 3 and last_ok is None):
        tries += 1
        if tries == 4: note = ""                     # three empty ones: one more try without notes
        t.directive = directive(p, state, v, t.user, t.char, note, t.player["about"], life, inner)
        reply, usage = call_voice(base + [{"role": "system", "content": t.directive}], extra=voice_body(getattr(t, "vopt", {})))
        t.think = reply.get("think")                 # her plan for this reply (config "voice": {"plan": true}), for the log
        if is_scene(p): beats_to_messages(reply, quotes)
        errs = K.validate(v, reply, state)
        if p.get("deep_judge") and not v["disclosure"].startswith(P.DISC_DEEP) and reply.get("messages"):
            try:
                if judge_deep(p["disclosure"]["deep"], reply["messages"]): errs.append(P.CHECK_DEEP_JUDGE)
            except Exception as e: errs.append(P.CHECK_DEEP_JUDGE_DOWN.format(e=e))
        nonempty = any(str(m).strip() for m in (reply.get("messages") or []))
        if nonempty: last_ok = (reply, usage, errs)
        if not hard(errs) and nonempty: break
        rejected.append(list(errs))
        note = retry_note(errs, t.user, t.char)
    if not any(str(m).strip() for m in (reply.get("messages") or [])) and last_ok: reply, usage, errs = last_ok
    if hard(errs):
        cut = K.surgery(v, reply, state)
        if cut: errs = K.validate(v, reply, state) + ["~хирургия: " + " | ".join(cut)]
    return reply, usage, errs, tries, rejected, offered

def retry_note(errs, user, char):
    """The validator's remarks back to the voice, with real names (the engine's checks still say «Мия»)."""
    return real_names(P.RETRY_NOTE.format(errors="; ".join(errs)), user, char)

def hard(errs):
    """Validator errors that reject a reply ('~' marks a note that does not)."""
    return [e for e in errs if not e.startswith("~")]

def feedback_of(reply):
    """Her self-report from the voice's JSON, cleaned: feelings 0..1, her open question, her promise."""
    r = reply.get("self") if isinstance(reply.get("self"), dict) else {}
    fb = {k: max(0.0, min(1.0, float(r[k]))) for k in K.FEEDBACK_KEYS if isinstance(r.get(k), (int, float))}
    for k in ("asked", "promised"):
        v = str(r.get(k) or "").strip()
        if v: fb[k] = v[:200]
    return fb

def note_what_she_said(t, reply, offered):
    """What she told is kept in the turn's state, so a swipe forgets it too: topics, gestures, events of her day."""
    state, said = t.state, " ".join(reply.get("messages", [])).lower()
    t.fb = feedback_of(reply)
    t.processed[-1]["fb"] = t.fb                              # read back before the next turn (replay), kept across swipes
    if t.fb.get("promised") and t.ev2_debug is not None:      # a promise is an intention now, not 5 turns later
        n, text = len(t.processed), t.fb["promised"]
        threading.Thread(target=lambda: EV2M.promise(t.cid, n, text, t.user, log), daemon=True).start()
    for topic, rx in K.TOPICS.items():
        if rx.search(said) and topic not in state.setdefault("amy_told", []): state["amy_told"].append(topic)
    if reply.get("action"): state.setdefault("amy_actions", []).append(reply["action"])
    about = str(reply.get("about_me") or "").strip()[:60]
    if about and about not in state.get("self_told", []): state["self_told"] = (state.get("self_told", []) + [about])[-12:]
    if t.vw:
        told = state.get("life_told", [])
        said_ids = [str(x) for x in reply["told"] if x] if isinstance(reply.get("told"), list) else []
        new = [e["id"] for e in offered if any(s == e["id"] or s.endswith("#" + e["id"].split("#")[1]) for s in said_ids)]
        state["life_told"] = LIFE.keep_told(told + [i for i in new if i not in told], t.L["day"]["date"])
        t.v["life"] = dict(now=f"{t.vw['time']} {t.vw['activity']}", busy=t.vw["busy"], mood=t.vw["mood"],
                           offered=[e["id"] for e in offered], told=new)

def journal(t, text, replayed, errs=(), tries=0, rejected=(), usage=None):
    rec = dict(t=datetime.datetime.now().isoformat(timespec="seconds"), chat=t.cid, profile=t.p["id"], player=t.player["id"], replayed=replayed,
               user_msg=t.conv[-1]["content"], sensor=t.processed[-1]["x"], verdict={k: x for k, x in t.v.items() if k != "scores"},
               reply=text, validator=list(errs), tries=tries, rejected=list(rejected), usage=usage or {}, ev2=getattr(t, "ev2_debug", None),
               think=getattr(t, "think", None),
               # for Studio's «Ядро» tab: where her feelings ended up, what the voice was told, how long it took
               state={k: round(float(t.state.get(k, 0) or 0), 3) for k in ("warmth", "playful", "irritation", "anxiety", "trust_pos", "trust_neg")},
               directive=getattr(t, "directive", ""), feedback=getattr(t, "fb", None), ms=dict(total=int((time.time() - t.t0) * 1000), memory=getattr(t, "ms_mem", 0)))
    open(os.path.join(CHATS, t.cid + ".log.jsonl"), "a", encoding="utf-8").write(json.dumps(rec, ensure_ascii=False) + "\n")

def resolve_profile(req, system_text, conv):
    """Thymos's own app names the profile; other clients get it guessed from the card's text."""
    pid = (req.get("thymos") or {}).get("profile")
    ps = load_profiles()
    if pid and pid in ps: return ps[pid]
    return pick_profile(system_text, ps, next((m["content"] for m in conv if m["role"] == "assistant"), ""))

def resolve_chat(req, conv, p):
    """Thymos's own app names the chat (app_<id>); other clients get it recognised by the greeting."""
    aid = (req.get("thymos") or {}).get("chat")
    if aid:
        cid = "app_" + re.sub(r"[^\w\-]", "_", str(aid))[:64]
        return cid, load_chat(cid)
    cid = chat_id(p, conv)
    return own_chat(cid, load_chat(cid), conv)

def handle_turn(req):
    msgs, system_text, conv = read_request(req)
    p = resolve_profile(req, system_text, conv)
    if p["id"] == "default" and CFG.get("auto_profiles", True):
        ensure_auto_profile(system_text)
    apply_profile(p)
    pre = (p.get("preset") or "").strip()                   # card's system prompt lost by the client: add the preset ourselves
    if pre and not preset_sent(p, system_text):
        msgs.insert(0, {"role": "system", "content": pre})
    cid, c = resolve_chat(req, conv, p)
    c.setdefault("player", active_player_id())              # a chat keeps the player it started with
    player = load_player(c["player"])
    t = types.SimpleNamespace(p=p, cid=cid, msgs=msgs, conv=conv, player=player, user=player["name"], char=p["char_name"], t0=time.time(),
                              vopt=voice_options(req))
    mem_bias = (0.0, 0.0)                                   # how her memories colour her mood: from ev2 below
    t.ev2, t.ev2_debug = None, None
    if p["id"] != "default":                        # long memory: before the core, its feeling shifts the turn
        seed = EV2M.ensure_seed(p, seed_card(p, system_text), t.user, call_voice, log)
        if seed:
            n = len(turn_keys(conv))
            prev_her = conv[-2]["content"] if len(conv) > 1 and conv[-2]["role"] == "assistant" else ""
            t.ev2_raw, mem_bias, t.ev2_debug = EV2M.recall(cid, n, seed, t.char, t.user, prev_her, conv[-1]["content"], call_voice,
                                                           random.Random(hash((cid, n)) & 0xffffffff), log)
            t.ms_mem = int((time.time() - t.t0) * 1000)
    now = time.time()
    chatting = bool(c.get("last_time")) and now - c["last_time"] < AWAKE_GAP_MIN * 60
    t.L, t.vw = her_day(cid, p, conv, t.user, system_text, chatting)
    keep_card(cid, system_text)
    t.processed, t.state, t.v, replayed = replay(c, p, conv, t.user, t.char, mem_bias, t.vw["mood"] if t.vw else 0.0, now)
    v, state = t.v, t.state
    if t.ev2_debug is not None:                             # secrets: full text only when the core opened the deep layer
        t.ev2 = EV2M.gate(t.ev2_raw, str(v.get("disclosure") or "").startswith(P.DISC_DEEP))
    if v.get("noticed"): v["noticed"] = [real_names(n, t.user, t.char) for n in v["noticed"]]   # journal and Studio show real names
    scene_verdict(v, p, conv[-1]["content"])
    v["plan"], v["hot"] = t.vopt["plan"], not t.vopt.get("thinking", True)
    usage, errs, tries, rejected = {}, [], 0, []
    if v.get("ended_already"):
        text = f"*({t.char} больше не будет отвечать.)*"
    elif v["mode"] == "silent" and not scene_silence(v):
        text = f"*({t.char} не отвечает.)*"
    else:
        reply, usage, errs, tries, rejected, offered = speak(t)
        prev_her = next((m["content"] for m in reversed(conv) if m["role"] == "assistant"), "")
        text = render(p, trim_emoji(p, v, reply, prev_her))
        note_what_she_said(t, reply, offered)
        if v["mode"] == "end_conversation":
            state["ended"] = True; text += f"\n\n*({t.char}: разговор окончен.)*"
    state["history"] = []
    c.update(processed=t.processed, state=state, last_time=now, head=conv_head(conv))
    save_chat(cid, c)
    journal(t, text, replayed, errs, tries, rejected, usage)
    if text and not v.get("ended_already") and (v["mode"] != "silent" or v.get("scene")):
        if t.ev2_debug is not None: ev2_keeper_later(cid, conv + [{"role": "assistant", "content": text}], len(t.processed), t.user, t.char)
    log(f"[{p['id']}] {cid} | {v['mode']}{' +mask' if v.get('mask') else ''} | trust {v.get('trust', '-')} | tries {tries} | {len(text)} chars")
    return text, usage

AWAKE_GAP_MIN = 40      # a message within this many minutes of the last one: she is still awake

def handle_initiate(req, rng=None):
    """Thymos's app asks (every few minutes) whether she texts the player first. The rules (initiative.py) decide; if she
    does, the core's verdict for «nothing happened» is taken on a copy of her state and the voice writes under it,
    checked like any reply. Her feelings are not moved by her own message. -> {text|None, kind, why}"""
    meta = req.get("thymos") or {}
    if not meta.get("chat"): raise ValueError("initiate needs thymos.chat")
    msgs = [dict(role=m["role"], content=content_text(m.get("content"))) for m in req.get("messages", [])]
    system_text = "\n\n".join(m["content"] for m in msgs if m["role"] == "system")
    conv = [m for m in msgs if m["role"] in ("user", "assistant")]
    p = resolve_profile(req, system_text, conv)
    apply_profile(p)
    cid, c = resolve_chat(req, conv, p)
    c.setdefault("player", active_player_id())
    player = load_player(c["player"])
    now, rules = time.time(), dict(meta.get("rules") or {})
    rules.setdefault("hour", datetime.datetime.now().hour + datetime.datetime.now().minute / 60)
    rules.setdefault("day", datetime.date.today().isoformat())
    state = c.get("state") or K.fresh_state(profile_start(p))
    if state.get("ended"): return {"text": None, "kind": None, "why": "разговор окончен"}
    L, vw = her_day(cid, p, conv, player["name"], system_text, False) if conv else ({}, None)
    kind, why = INIT.due(p, state, c.get("initiative") or {}, vw, rules, now, rng or random.Random())
    if not kind: return {"text": None, "kind": None, "why": why}
    st = copy.deepcopy(state); st["history"] = to_core_history(conv)
    gap = min(CFG["max_gap_h"], (now - c["last_time"]) / 3600.0) if c.get("last_time") else 0.05
    v = K.core_step(st, INIT.neutral_x(), gap, random.Random(int(now)))
    if v["mode"] in ("silent", "end_conversation"): return {"text": None, "kind": None, "why": "не в настроении писать"}
    t = types.SimpleNamespace(p=p, cid=cid, conv=conv, player=player, user=player["name"], char=p["char_name"], t0=now,
                              msgs=msgs + [{"role": "system", "content": P.INITIATE[kind].format(why=why)}],
                              processed=c.get("processed") or [], state=st, v=v, L=L, vw=vw, ev2=None, ev2_debug=None,
                              vopt=voice_options(req))
    v["plan"], v["hot"] = t.vopt["plan"], not t.vopt.get("thinking", True)
    reply, usage, errs, tries, rejected, _offered = speak(t)
    text = render(p, reply).strip()
    if not text: return {"text": None, "kind": None, "why": "голос не написал"}
    c["initiative"] = INIT.record(c.get("initiative") or {}, kind, rules, now)
    save_chat(cid, c)
    try:
        open(os.path.join(CHATS, cid + ".initiative.jsonl"), "a", encoding="utf-8").write(json.dumps(dict(
            t=datetime.datetime.now().isoformat(timespec="seconds"), kind=kind, why=why, mode=v["mode"], reply=text,
            validator=list(errs), tries=tries, usage=usage), ensure_ascii=False) + "\n")
    except Exception: pass
    log(f"[{p['id']}] {cid} | initiative {kind}: {why} | {v['mode']} | tries {tries}")
    return {"text": text, "kind": kind, "why": why}

def lie_judge(earlier, now):
    """The voice model as the lie judge: rare (only when the sensor quotes an earlier claim), consequential (a lie hurts trust)."""
    out = chat_json(CFG["upstream"], [{"role": "system", "content": P.LIE_SYSTEM_VOICE},
                                      {"role": "user", "content": P.LIE_USER.format(earlier=earlier, now=now)}],
                    600, 0.0, 60, extra={"thinking": {"type": "disabled"}}, log=log)
    return bool(out.get("incompatible"))

if CFG.get("lie_judge", "voice") == "voice": K.LIE_JUDGE = lie_judge

def tone_judge(hist, move, actor, target):
    """The voice model reads again a move the sensor scored in the unsure middle (insult 0.2–0.5, pressure 0.3–0.6)."""
    out = chat_json(CFG["upstream"], [{"role": "system", "content": P.TONE_SYSTEM.format(actor=actor, target=target)},
                                      {"role": "user", "content": P.TONE_USER.format(hist=hist or P.EMPTY, actor=actor, move=move)}],
                    300, 0.0, 60, extra={"thinking": {"type": "disabled"}}, log=log)
    log(f"tone judge: insult {out.get('insult')} pressure {out.get('pressure')} | {out.get('why', '')}")
    return out

def cloud_json(messages, schema):
    """The sensor and its judges on the voice provider, no reasoning (config "sensor": "cloud", the default).
    Bench 2026-11-16 (tools/bench): 45/50 hand cases vs 23/50 for qwen3.5:4b, action type 132/168 vs 45/168, ~2 s a reading."""
    m = [dict(messages[0], content=messages[0]["content"] + "\n\n" + K.schema_text(schema))] + messages[1:]
    return chat_json(CFG["upstream"], m, 1500, 0.0, 60, extra={"thinking": {"type": "disabled"}}, log=log)

SENSOR_CLOUD = CFG.get("sensor", "cloud") == "cloud"
if SENSOR_CLOUD: K.CLOUD = cloud_json
# the tone re-check exists for the 4B's unsure middle; a cloud sensor reading itself again adds nothing
if CFG.get("tone_judge", "voice") == "voice" and not SENSOR_CLOUD: K.TONE_JUDGE = tone_judge


def seed_card(p, system_text):
    """What the memory tree is built from: the card, plus what the profile says she hides."""
    card = p.get("bio") or system_text or ""
    d = p.get("disclosure") or {}
    extra = "\n".join(f"{k}: {v}" for k, v in d.items() if isinstance(v, str) and v.strip())
    return card + (("\n\nЧто она раскрывает по уровням доверия (deep — тайное):\n" + extra) if extra else "") + \
        (("\n\nКанон: " + p["canon"]) if isinstance(p.get("canon"), str) and p.get("canon") else "")

def ev2_keeper_later(cid, msgs, n_turns, user, char):
    """Every 5 turns, after the reply is sent: the ev2 keeper adds what she will remember to this turn's memory."""
    if n_turns % 5: return
    text = "\n".join(f"{user if m['role'] == 'user' else char}: {m['content']}" for m in msgs[-11:])
    def run():
        try: EV2M.keep(cid, n_turns, text, char, user, call_voice, log)
        except Exception as e: log(f"[ev2] {cid}: keeper failed ({e})")
    threading.Thread(target=run, daemon=True).start()

# ------------------------------------------------------------------ her diary, written while the player is away
DIARY_SCAN_S = 300
_writing = set()

def diary_once(now=None):
    """Every chat whose evening is over gets its diary entry (one voice-model call each; diary.due decides)."""
    now = now or time.time()
    profiles = load_profiles()
    for f in sorted(os.listdir(CHATS)):
        if not (f.startswith(("chat_", "app_")) and f.endswith(".json")) or f.count(".") != 1: continue
        cid = f[:-5]
        if cid in _writing: continue
        c = load_chat(cid)
        lt = c.get("last_time")
        if not lt or not (DIARY.IDLE_H * 3600 <= now - lt <= DIARY.FRESH_DAYS * 86400): continue
        rows = DIARY.log_rows(cid)
        p = profiles.get(rows[-1].get("profile")) if rows else None
        if not p or p["id"] == "default" or p.get("diary") is False or not DIARY.due(cid, c, p, now): continue
        player = load_player(c.get("player"))
        card = p.get("bio") or (open(os.path.join(CHATS, cid + ".system.txt"), encoding="utf-8").read()
                                if os.path.exists(os.path.join(CHATS, cid + ".system.txt")) else "")
        _writing.add(cid)
        try: DIARY.write(cid, c, p, player["name"], card, EV2M.brief(cid, player["name"]), MEM.last_summary(cid), life_call, log)
        finally: _writing.discard(cid)

def diary_loop():
    while True:
        time.sleep(DIARY_SCAN_S)
        if not CFG.get("diary", True): continue
        try: diary_once()
        except Exception as e: log(f"[diary] scan failed: {e}")

# ------------------------------------------------------------------ HTTP (OpenAI-compatible)
SEEN = {}                                   # ip (+ " probe") -> what that client last did (for the log)
def seen(hd, kind, **kw):
    if "probe=studio" in hd.path: return             # Studio's own health poll every few seconds
    ip, start, probe = hd.client_address[0], kw.pop("start", False), "probe=" in hd.path
    r = SEEN.setdefault(ip + (" probe" if probe else ""), {"ip": ip, "first": time.time(), "count": 0})   # a browser test never hides a real client
    r.update(t=time.time(), kind=kind, host=hd.headers.get("Host", ""), ua=hd.headers.get("User-Agent", "")[:160],
             probe=probe, **kw)
    if start: r.update(count=r["count"] + 1, turn_t=time.time(), ok=None, error=None)   # a turn is running
    if kind == "models": r["models_t"] = time.time()
    if len(SEEN) > 20: SEEN.pop(min(SEEN, key=lambda k: SEEN[k]["t"]))

TOKEN = None          # set at start (new_token): Studio sends it as X-Thymos-Key; a web page cannot read the file

def new_token(folder=HERE):
    """A fresh secret for this run, in <core>/.core_token (Studio reads it there; browsers cannot)."""
    tok = secrets.token_urlsafe(32)
    write_json(os.path.join(folder, ".core_token.json"), {"token": tok})
    return tok

class H(BaseHTTPRequestHandler):
    def _hdr(self, code=200, ctype="application/json"):
        self.send_response(code); self.send_header("Content-Type", ctype); self.end_headers()
    def log_message(self, *a): pass
    def local_host(self):
        """Host is this PC's own name: another name resolving to 127.0.0.1 is DNS rebinding from a web page."""
        return (self.headers.get("Host") or "").lower().rsplit(":", 1)[0] in ("127.0.0.1", "localhost", "[::1]")
    def from_studio(self):
        return self.local_host() and bool(TOKEN) and hmac.compare_digest(self.headers.get("X-Thymos-Key", ""), TOKEN)
    def refuse(self):
        self._hdr(403); self.wfile.write(b'{"error":"thymos core: only Studio may call it"}')
    def do_GET(self):
        if not self.local_host(): return self.refuse()
        seen(self, "models" if "/models" in self.path else "ping")
        if self.path.split("?")[0].rstrip("/").endswith("/models"):
            self._hdr(); self.wfile.write(json.dumps({"object": "list", "data": [{"id": m, "object": "model", "owned_by": "local"} for m in ("thymos", "kira-core")]}).encode())
        else:
            self._hdr(); self.wfile.write(b'{"status":"thymos core is running"}')
    def do_POST(self):
        if not self.from_studio(): return self.refuse()
        if self.path.split("?")[0].rstrip("/") == "/thymos/initiate":
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            try:
                with LOCK: out = handle_initiate(req)
            except Exception as e:
                log("ERROR initiate", e); traceback.print_exc()
                self._hdr(500); self.wfile.write(json.dumps({"error": f"thymos: {e}"}, ensure_ascii=False).encode()); return
            self._hdr(); self.wfile.write(json.dumps(out, ensure_ascii=False).encode()); return
        if not self.path.rstrip("/").endswith("/chat/completions"):
            seen(self, "bad_path", path=self.path[:120])          # e.g. a client's Base URL ends in /v1/v1 or lacks /v1
            self._hdr(404); self.wfile.write(b'{"error":"not found"}'); return
        req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        seen(self, "chat", start=True, model=req.get("model"), stream=bool(req.get("stream")))
        try:
            req["_host"] = self.headers.get("Host", "")
            with LOCK: text, usage = handle_turn(req)
            seen(self, "chat", ok=True)
        except Exception as e:
            seen(self, "chat", ok=False, error=str(e)[:200])
            log("ERROR", e); traceback.print_exc()
            self._hdr(500); self.wfile.write(json.dumps({"error": {"message": f"thymos: {e}"}}).encode()); return
        rid, now, model = "chatcmpl-" + h(str(time.time())), int(time.time()), req.get("model", "thymos")
        if req.get("stream"):
            self._hdr(200, "text/event-stream")
            for delta, fin in (({"role": "assistant", "content": text}, None), ({}, "stop")):
                chunk = {"id": rid, "object": "chat.completion.chunk", "created": now, "model": model,
                         "choices": [{"index": 0, "delta": delta, "finish_reason": fin}]}
                self.wfile.write(b"data: " + json.dumps(chunk, ensure_ascii=False).encode() + b"\n\n")
            self.wfile.write(b"data: [DONE]\n\n")
        else:
            self._hdr()
            self.wfile.write(json.dumps({"id": rid, "object": "chat.completion", "created": now, "model": model,
                                         "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}],
                                         "usage": {"prompt_tokens": usage.get("prompt_tokens", 0), "completion_tokens": usage.get("completion_tokens", 0),
                                                   "total_tokens": usage.get("total_tokens", 0)}}, ensure_ascii=False).encode())

def bind_addr(cfg):
    """The core listens on this PC only, whatever an old config says: the phone reaches Studio, Studio reaches the core."""
    return ("127.0.0.1", int(cfg.get("port", 5005)))

if __name__ == "__main__":
    TOKEN = new_token()
    srv = ThreadingHTTPServer(bind_addr(CFG), H)
    threading.Thread(target=diary_loop, daemon=True).start()
    log(f"thymos core: http://127.0.0.1:{CFG['port']}/v1  (model 'thymos'; profiles: {', '.join(load_profiles())})")
    srv.serve_forever()
