# Studio side of Thymos: chats as a readable story, the core's feelings and memory (editable), character profiles,
# a character generator (card + lorebook + preset + core profile).
import json, os, re, sys, datetime, hashlib

ROOT = os.path.dirname(os.path.abspath(__file__))
KRP = os.environ.get("THYMOS_CORE") or os.path.normpath(os.path.join(ROOT, "..", "core"))   # the core lives next to the studio
CHATS = os.path.join(KRP, "chats"); os.makedirs(CHATS, exist_ok=True)
PROFILES = os.path.join(KRP, "profiles")
if KRP not in sys.path: sys.path.insert(0, KRP)
import memory as core_memory                      # the core's own modules: same rules, same files, no copies here
import ev2mem as core_ev2
import life as core_life
import diary as core_diary
from shared import read_json, write_json, chat_json, pc_utc, char_utc, strip_meta
import prompts as P                               # every text a model reads (core/prompts.py)
CHARS = os.path.join(ROOT, "characters"); os.makedirs(CHARS, exist_ok=True)
FEELINGS = ["warmth", "playful", "irritation", "anxiety", "trust_pos", "trust_neg"]
GENES = ["tease", "vulnerability", "lie_intolerance", "pace_sensitivity", "flirt_appetite", "grudge",
         "self_preservation", "openness", "loneliness"]

def cfg():
    fp = os.path.join(KRP, "config.json")
    return json.load(open(fp if os.path.exists(fp) else os.path.join(KRP, "config.example.json"), encoding="utf-8"))

def safe_id(s):
    return re.sub(r"[^A-Za-z0-9_\-]", "", str(s or ""))[:80]

def voice_json(system, user, max_tokens=3000, temperature=0.7, timeout=240):
    """One JSON answer from the core's voice model (config "upstream")."""
    return chat_json(cfg()["upstream"], [{"role": "system", "content": system + "\n" + P.QUOTES_RULE},
                                         {"role": "user", "content": user}], max_tokens, temperature, timeout)

# ---------------------------------------------------------------- files of a chat and a profile
def _chat(cid):
    return read_json(os.path.join(CHATS, safe_id(cid) + ".json"), {})

def _chat_write(cid, c):
    write_json(os.path.join(CHATS, safe_id(cid) + ".json"), c)

def _chat_state(cid):
    return _chat(cid).get("state") or {}

def _profile(pid):
    return read_json(os.path.join(PROFILES, safe_id(pid) + ".json"), {})

# ---------------------------------------------------------------- memory (core/ev2mem.py tree, core/memory.py summary), her day (core/life.py)
def memory_get(cid):
    cid = safe_id(cid)
    return {"tree": core_ev2.view(cid, (player_of_chat(cid) or {}).get("name", "собеседник")), "summary": core_memory.summary(cid),
            "life": life_get(cid), "diary": core_diary.entries(cid)[::-1]}

def memory_edit(cid, d):
    cid = safe_id(cid)
    if any(k in d for k in ("life_goal", "life_week", "life_reset")): return life_edit(cid, d)
    if d.get("summary_text") is not None and d.get("summary_id") is not None:
        core_memory.set_summary(cid, d["summary_id"], d["summary_text"])
    if d.get("recompact"): core_memory.drop_summaries(cid)
    if d.get("diary_delete"): core_diary.delete(cid, str(d["diary_delete"]))

def _chat_tz(cid):
    """Her UTC offset in this chat (from the profile of its last turn)."""
    rows = _log_rows(cid)
    return char_utc(_profile(rows[-1].get("profile")) if rows else {})

def life_get(cid):
    """Her day plan (core/life.py): goals, schedule, events and which of them she has told; None before the first day."""
    L = core_life.load(safe_id(cid))
    if not L.get("day"): return None
    vw = core_life.view(L, _chat_tz(cid))
    return {"week": L.get("week") or {}, "day": L["day"], "told": _chat_state(cid).get("life_told", []),
            "now": ({k: vw[k] for k in ("time", "activity", "place", "busy", "mood", "lhour")} if vw else None)}

def life_edit(cid, d):
    cid = safe_id(cid)
    if d.get("life_reset"):                          # the core builds a new day on the next turn
        if os.path.exists(core_life.path(cid)): os.remove(core_life.path(cid))
        return
    L = core_life.load(cid)
    if not L.get("day"): return
    if d.get("life_goal") is not None: L["day"]["goal"] = str(d["life_goal"]).strip()[:160]
    if d.get("life_week") is not None:
        w = str(d["life_week"]).strip()[:160]
        L["week"] = {"text": w, "since": (L.get("week") or {}).get("since") or L["day"]["date"]} if w else None
    core_life.save(cid, L)

# ---------------------------------------------------------------- players (who plays: name, traits, look)
PLAYERS = os.path.join(KRP, "players"); os.makedirs(PLAYERS, exist_ok=True)

def _cfg_write(c):
    write_json(os.path.join(KRP, "config.json"), c, indent=2)

def player_get(pid):
    fp = os.path.join(PLAYERS, safe_id(pid) + ".json")
    return read_json(fp) if pid and os.path.exists(fp) else None

def player_active(pid):
    pl = player_get(pid)
    c = cfg(); c["active_player"] = pl["id"] if pl else ""
    if pl: c["user_name"] = pl["name"]
    _cfg_write(c)
    return {"active": c["active_player"]}

def player_save(d):
    pid = safe_id(d.get("id")) or "p" + hashlib.sha1(os.urandom(8)).hexdigest()[:8]
    try: tz = max(-12.0, min(14.0, float(d.get("tz"))))
    except (TypeError, ValueError): tz = (player_get(pid) or {}).get("tz", pc_utc())
    pl = {"id": pid, "name": str(d.get("name") or "").strip()[:40] or "Собеседник",
          "about": str(d.get("about") or "").strip()[:1200], "look": str(d.get("look") or "").strip()[:400], "tz": tz}
    write_json(os.path.join(PLAYERS, pid + ".json"), pl, indent=1)
    if not cfg().get("active_player") or cfg().get("active_player") == pid: player_active(pid)
    return pl

def players_list():
    out = []
    for fn in sorted(os.listdir(PLAYERS)):
        if fn.endswith(".json"):
            pl = read_json(os.path.join(PLAYERS, fn))
            if pl: out.append(pl)
    if not out:                                   # first run: the old "your name" setting becomes the first player
        out = [player_save({"name": cfg().get("user_name", "Собеседник")})]
    return {"active": cfg().get("active_player", ""), "players": out, "pc_utc": pc_utc()}

def player_delete(pid):
    fp = os.path.join(PLAYERS, safe_id(pid) + ".json")
    if os.path.exists(fp): os.remove(fp)
    if cfg().get("active_player") == safe_id(pid):
        rest = players_list()["players"]
        player_active(rest[0]["id"] if rest else "")

def player_of_chat(cid):
    """The player a chat was started with (older chats: the active one)."""
    return player_get(_chat(cid).get("player")) or player_get(cfg().get("active_player")) or {"id": "", "name": cfg().get("user_name", "Собеседник"), "about": "", "look": ""}

def chat_set_player(cid, pid):
    c = _chat(cid); c["player"] = safe_id(pid); _chat_write(cid, c)

# ---------------------------------------------------------------- chats
def _log_rows(cid):
    fp = os.path.join(CHATS, safe_id(cid) + ".log.jsonl")
    if not os.path.exists(fp): return []
    rows = []
    for l in open(fp, encoding="utf-8").read().splitlines():
        try: rows.append(json.loads(l))
        except Exception: pass
    # the log keeps every swipe; the story is the LAST version of each player message, in order
    story, pos = [], {}
    for r in rows:
        r["user_msg"] = strip_meta(r.get("user_msg") or "")   # old entries still carry a client's instructions
        k = r["user_msg"].strip()
        if k in pos: story[pos[k]] = r
        else: pos[k] = len(story); story.append(r)
    return story

def turns_raw(cid, limit=200):
    """Every journaled turn, swipes included, newest first: Studio's «Ядро» tab."""
    fp = os.path.join(CHATS, safe_id(cid) + ".log.jsonl")
    if not os.path.exists(fp): return []
    rows = []
    for l in open(fp, encoding="utf-8").read().splitlines():
        try: rows.append(json.loads(l))
        except Exception: pass
    later = set()
    for i in range(len(rows) - 1, -1, -1):              # a turn re-asked later with the same message was swiped away
        k = strip_meta(rows[i].get("user_msg") or "").strip()
        rows[i]["user_msg"], rows[i]["i"], rows[i]["swiped"] = k, i, k in later
        later.add(k)
    return rows[::-1][:limit]

def char_name_of(profile_id):
    return _profile(profile_id).get("char_name")

def _diary_tip(cid):                              # newest diary entry: the desktop shell notifies when it changes
    d = (core_diary.entries(cid) or [{}])[-1]
    return {"diary_at": d.get("created") or "", "thought": (d.get("thought") or "")[:160]}

def chats_list():
    out = []
    for fn in os.listdir(CHATS):
        if not fn.endswith(".log.jsonl"): continue
        cid = fn[:-len(".log.jsonl")]
        rows = _log_rows(cid)
        if not rows: continue
        last, st = rows[-1], _chat_state(cid)
        out.append({"id": cid, "profile": last.get("profile"), "name": char_name_of(last.get("profile")) or last.get("profile"),
                    "turns": len(rows), "t": last.get("t"), "last": (last.get("reply") or "")[:140],
                    "trust": round((st.get("trust_pos", 0) or 0) - 0.5 * (st.get("trust_neg", 0) or 0), 2),
                    **_diary_tip(cid)})
    return sorted(out, key=lambda x: x["t"] or "", reverse=True)

_OLD_NOTICED = (("Мия её задела", "её задели последние слова собеседника"),
                 ("Мия снова лезет туда, где ей уже отказали", "снова давят там, где она уже отказала"),
                 ("Мия противоречит себе: раньше говорила", "собеседник противоречит себе: раньше было сказано"))

def _old_noticed(n, user, char):
    """Journals written before 2026-11-11 use the first stand's names and a female player: rewrite them neutrally."""
    for old, new in _OLD_NOTICED: n = n.replace(old, new)
    return n.replace("Мии", user).replace("Мия", user).replace("Эми", char)

def chat_story(cid, illustrations):
    rows, st = _log_rows(cid), _chat_state(cid)
    turns = []
    for i, r in enumerate(rows):
        v, s = r.get("verdict") or {}, r.get("sensor") or {}
        why = [f"{k} {s[k]:.1f}" for k in ("care", "flirt", "humor", "sincerity", "insult", "pressure") if isinstance(s.get(k), (int, float)) and s[k] >= 0.3]
        if s.get("request_type") not in (None, "none"): why.append("просьба: " + s["request_type"])
        turns.append({"i": i, "t": r.get("t"), "user": r.get("user_msg"), "reply": r.get("reply"), "mode": v.get("mode_ru"),
                      "mask": v.get("mask"), "noticed": v.get("noticed") or [], "why": why, "tries": r.get("tries"),
                      "images": [g for g in illustrations if g["meta"].get("chat") == cid and g["meta"].get("turn") == i]})
    prof = rows[-1].get("profile") if rows else None
    pl = player_of_chat(cid)
    char = char_name_of(prof) or prof or ""
    for t in turns:   # older journals: the engine's internal names «Мия»/«Эми» -> the real ones
        t["noticed"] = [_old_noticed(n, pl["name"], char) for n in t["noticed"]]
    return {"id": cid, "profile": prof, "name": char_name_of(prof) or prof, "user": pl["name"], "player": pl.get("id", ""),
            "feelings": {k: st.get(k) for k in FEELINGS}, "body": st.get("body"), "turns": turns}

def chat_set_feelings(cid, vals):
    c = _chat(cid)
    for k in FEELINGS:
        if k in vals:
            c["state"][k] = max(0.0, min(1.0, float(vals[k])))
    _chat_write(cid, c)

def chat_delete(cid):
    cid = safe_id(cid)
    for ext in (".json", ".log.jsonl", ".system.txt", ".life.json", ".diary.json"):
        fp = os.path.join(CHATS, cid + ext)
        if os.path.exists(fp): os.remove(fp)
    core_memory.forget_chat(cid)
    core_ev2.forget(cid)

# ---------------------------------------------------------------- profiles (the core's view of a character)
def profiles_list():
    out = []
    for fn in sorted(os.listdir(PROFILES)):
        if not fn.endswith(".json"): continue
        p = read_json(os.path.join(PROFILES, fn))
        if p is None: continue
        out.append({"id": fn[:-5], "char_name": p.get("char_name"), "match": p.get("match", []), "canon": p.get("canon", ""),
                    "genome": p.get("genome", {}), "disclosure": p.get("disclosure", {}), "show_actions": p.get("show_actions"),
                    "messenger_style": p.get("messenger_style"), "auto": bool(p.get("generated")), "nsfw": bool(p.get("nsfw")),
                    "relation": p.get("relation") or "strangers", "start": p.get("start") or {}, "tz_shift_h": p.get("tz_shift_h", 0), "tz_char": p.get("tz_char"), "tz_player": p.get("tz_player"),
                    "pc_utc": pc_utc(),
                    "relation_quote": ((p.get("generated") or {}).get("evidence") or {}).get("relation", {}).get("quote", "")})
    return out

def profile_save(d):
    pid = safe_id(d.get("id"))
    fp = os.path.join(PROFILES, pid + ".json")
    p = json.load(open(fp, encoding="utf-8"))
    if "char_name" in d: p["char_name"] = str(d["char_name"])[:60]
    if "match" in d: p["match"] = [m.strip() for m in d["match"] if m.strip()][:6]
    if "canon" in d: p["canon"] = str(d["canon"])[:3000]
    if "nsfw" in d: p["nsfw"] = bool(d["nsfw"])
    if d.get("format") in ("messenger", "scene"):      # messenger: texting, one *gesture* line + messages; scene: together, paragraphs
        m = d["format"] == "messenger"
        p["messenger_style"], p["show_actions"] = m, True
        p["medium"] = P.MEDIUM_MESSENGER if m else P.MEDIUM_SCENE
    if "relation" in d: p["relation"] = safe_id(d["relation"]) or "strangers"
    for k in ("tz_char", "tz_player"):                  # UTC offsets: where she lives / where you live in this story
        if k in d:
            try: p[k] = max(-12.0, min(14.0, float(d[k])))
            except (TypeError, ValueError): pass
    if isinstance(d.get("start"), dict):                 # the numbers a new game starts from (relationship preset, tweaked)
        st = d["start"]
        p["start"] = {"days": max(0, min(36500, int(float(st.get("days", 0))))),
                      **{k: round(max(0.0, min(0.95, float(st.get(k, 0)))), 2) for k in ("trust", "warmth", "playful")}}          # 18+: set by the player; the image age check still runs on every picture
    for k in GENES:
        if k in (d.get("genome") or {}):
            p["genome"][k] = round(max(0.0, min(1.0, float(d["genome"][k]))), 2)
    for k in ("light", "personal", "deep"):
        if k in (d.get("disclosure") or {}):
            p.setdefault("disclosure", {})[k] = str(d["disclosure"][k])[:300]
    write_json(fp, p, indent=2)

# ---------------------------------------------------------------- character generator

GENE_RU = {"tease": "колкость", "vulnerability": "ранимость", "lie_intolerance": "нетерпимость ко лжи", "pace_sensitivity": "не терпит спешки",
           "flirt_appetite": "тяга к флирту", "grudge": "злопамятность", "self_preservation": "трудно довести до разрыва",
           "openness": "открытость", "loneliness": "тяга к общению"}
GENE_VAL = {"low": 0.2, "high": 0.8}

def _author_settings(o):
    """The creator's optional choices -> lines the card writer must follow."""
    j = lambda k: ", ".join(str(x) for x in (o.get(k) or []) if str(x).strip())
    t = lambda k: ("; ".join(str(x).strip() for x in o[k] if str(x).strip()) if isinstance(o.get(k), list)
                   else str(o.get(k) or "").strip())[:600]
    rows = [("Тропы и динамика", j("tropes")), ("Возраст", t("age")), ("Кто она", t("role")), ("Мир и место", t("world")),
            ("Темперамент", j("traits")), ("Манера речи", j("speech")), ("Чего хочет", t("wants")), ("Страхи и раны", t("fears")),
            ("Секреты (от лёгкого к глубокому)", t("secret")), ("Границы, чего не потерпит", t("limits")),
            ("Кто они друг другу в начале", engine_rel_ru(o.get("relation"))),
            ("Черты", ", ".join(f"{GENE_RU[k]} — {'высокая' if v == 'high' else 'низкая'}" for k, v in (o.get("genes") or {}).items()
                                if k in GENE_RU and v in GENE_VAL)),
            ("Рейтинг", "18+: откровенные сцены допустимы, когда сюжет к ним подойдёт" if o.get("nsfw") else "без откровенных сцен")]
    rows = [f"- {k}: {v}" for k, v in rows if v]
    return "Настройки автора:\n" + "\n".join(rows) + "\n" if rows else ""

def engine_rel_ru(k):
    from engine import RELATIONS
    return RELATIONS[k]["ru"] if k in RELATIONS and k != "strangers" else ("незнакомцы" if k == "strangers" else "")

def char_generate(idea, opts):
    tone = ", ".join(opts.get("genres") or []) or opts.get("tone") or P.CARD_TONE_DEFAULT
    fmt = P.CARD_FMT_SCENE if opts.get("format") != "messenger" else P.CARD_FMT_MESSENGER
    user = P.CARD_USER.format(idea=idea.strip(), tone=tone, fmt=fmt, extra=_author_settings(opts),
                              name_line=P.CARD_NAME_LINE.format(name=opts["name"]) if opts.get("name") else "",
                              player=cfg().get("user_name", "{{user}}"))
    d = voice_json(P.CARD_SYSTEM, user, max_tokens=10000, temperature=0.8, timeout=400)
    for k in ("description", "personality", "scenario", "first_mes", "mes_example", "secrets", "creator_notes"):
        if isinstance(d.get(k), list): d[k] = "\n\n".join(map(str, d[k]))   # the model sometimes lists what should be text
    cid = datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + hashlib.sha1(d.get("name", "x").encode()).hexdigest()[:6]
    d.update(id=cid, idea=idea, opts=opts, created=datetime.datetime.now().isoformat(timespec="seconds"))
    os.makedirs(os.path.join(CHARS, cid), exist_ok=True)
    write_json(os.path.join(CHARS, cid, "char.json"), d, indent=1)
    return d

def char_get(cid):
    return json.load(open(os.path.join(CHARS, safe_id(cid), "char.json"), encoding="utf-8"))

def char_save(cid, d):
    cur = char_get(cid)
    for k in ("name", "description", "personality", "scenario", "first_mes", "mes_example", "secrets",
              "creator_notes", "lorebook", "preset", "tags", "portrait", "core_profile"):
        if k in d: cur[k] = d[k]
    write_json(os.path.join(CHARS, safe_id(cid), "char.json"), cur, indent=1)
    try: _sync_profile_preset(cur)
    except Exception: pass
    return cur

def chars_list():
    out = []
    for cid in sorted(os.listdir(CHARS), reverse=True):
        try: d = char_get(cid)
        except Exception: continue
        out.append({"id": cid, "name": d.get("name"), "created": d.get("created"), "portrait": d.get("portrait"),
                    "notes": d.get("creator_notes", ""), "core_profile": d.get("core_profile")})
    return out

def preset_prompt(d):
    """The preset as one system prompt (goes into the chat's system text and into the core profile)."""
    p = d.get("preset") or {}
    return "\n\n".join(p[k].strip() for k in ("main", "style", "tone") if (p.get(k) or "").strip())

def _sync_profile_preset(d):
    pid = d.get("core_profile")
    fp = pid and os.path.join(PROFILES, pid + ".json")
    if fp and os.path.exists(fp):
        prof = read_json(fp)
        greet = (d.get("first_mes") or "")[:400]
        if prof.get("preset") != preset_prompt(d) or prof.get("greeting") != greet:
            prof["preset"], prof["greeting"] = preset_prompt(d), greet      # the core knows her by both
            write_json(fp, prof, indent=2)

# profile fields set in Studio or by hand: a rebuild from the card must not reset them (18+ used to switch itself off)
KEEP_ON_REBUILD = ("nsfw", "start", "tz_player", "apologizes", "mode_ru", "mask_ru", "life", "deep_judge", "body", "diary")

def make_core_profile(cid):
    """Build the core's profile from the generated card with the proxy's own generator (3 reads, median, quotes)."""
    d = char_get(cid)
    card_txt = "\n\n".join([d.get("name", ""), d.get("description", ""), d.get("personality", ""), d.get("scenario", ""),
                            d.get("first_mes", "")])
    src = os.path.join(CHARS, safe_id(cid), "card.txt")
    open(src, "w", encoding="utf-8").write(card_txt)
    import make_profile                                   # heavy (imports the proxy): only when a profile is built
    pid = "gen_" + safe_id(cid)
    old = read_json(os.path.join(PROFILES, pid + ".json")) or {}
    prof, _ = make_profile.generate(src, pid)
    # a rebuild reads the genes from the card again, but keeps what the player set by hand and the card cannot say
    for k in KEEP_ON_REBUILD:
        if k in old: prof[k] = old[k]
    prof["greeting"] = (d.get("first_mes") or "")[:400]    # the core also knows her by her greeting, whatever the preset
    name = (d.get("name") or "").split()
    # the full name, and without a patronymic («Вера Сергеевна Волкова» -> «Вера Волкова»); the core also knows her by her preset
    prof["match"] = list(dict.fromkeys([" ".join(name)] + ([f"{name[0]} {name[-1]}"] if len(name) == 3 else []))) if name else prof.get("match", [])
    prof["preset"] = preset_prompt(d)                      # the proxy adds it if a client drops the card's system prompt
    prof["bio"] = "\n\n".join(x for x in (d.get("name", ""), d.get("description", ""), d.get("personality", ""),
                                             d.get("scenario", "")) if x)[:3000]   # her life generator reads who she is from here
    o = d.get("opts") or {}                               # what was chosen in «Создать» beats what a reading guessed
    for k, v in (o.get("genes") or {}).items():
        if k in prof.get("genome", {}) and v in GENE_VAL: prof["genome"][k] = GENE_VAL[v]
    if "relation" not in old and o.get("relation"): prof["relation"] = safe_id(o["relation"])
    if "nsfw" not in old and "nsfw" in o: prof["nsfw"] = bool(o["nsfw"])
    if "messenger_style" not in old and o.get("format") in ("messenger", "scene"):
        m = o["format"] == "messenger"
        prof["messenger_style"], prof["show_actions"] = m, True
        prof["medium"] = P.MEDIUM_MESSENGER if m else P.MEDIUM_SCENE
    tz = o.get("tz")                                       # her time zone chosen in «Создать»
    if tz is not None:
        try: prof["tz_char"] = float(tz)
        except (TypeError, ValueError): pass
    write_json(os.path.join(PROFILES, pid + ".json"), prof, indent=2)
    char_save(cid, {"core_profile": pid})
    return pid
