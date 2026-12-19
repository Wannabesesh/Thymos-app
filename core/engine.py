# Thymos engine: the character's inner life, deterministic.
#   extract()   - the sensor (DeepSeek via CLOUD, or qwen in Ollama with "sensor": "local") measures the player's last move: insult, care, flirt, pressure, requests, facts
#   core_step() - affect state (warmth, playfulness, irritation, anxiety, trust) decays and reacts; returns a verdict:
#                 mode, mask, what she noticed, what she may disclose, which requests she grants, silence, leaving
#   validate() / surgery() - checks the voice model's reply against the verdict and cuts what breaks it
# Character-specific settings (GENOME, DISC_TEXT, TOPICS, DEEP, ROUTINE) are module globals that proxy.apply_profile() sets.
# Historical names: "Эми" is the character, "Мия" the player (state keys like amy_told keep them for saved chats).
import json, math, random, re, urllib.request
import prompts as P      # every text a model reads

OLLAMA = "http://127.0.0.1:11434/api/chat"
EXTRACTOR = "qwen3.5:4b"

# ---------------------------------------------------------------- extractor (social senses, messenger)
X_ACTIONS = ["greet", "small_talk", "joke", "flirt", "compliment", "question_personal", "self_disclosure",
             "support", "request", "pressure", "insult", "apology", "contradiction", "withdraw", "goodbye"]
X_SCHEMA = {"type": "object", "properties": {
    "observations": {"type": "string"},
    "action_type": {"type": "string", "enum": X_ACTIONS},
    "insult": {"type": "number"}, "care": {"type": "number"}, "flirt": {"type": "number"},
    "pressure": {"type": "number"}, "disclosure": {"type": "number"}, "sincerity": {"type": "number"},
    "humor": {"type": "number"}, "contradiction": {"type": "number"}, "intrusive_question": {"type": "number"},
    "boundary_violation": {"type": "boolean"}, "new_facts": {"type": "array", "items": {"type": "string"}},
    "insult_target": {"type": "string", "enum": ["Эми", "третье лицо", "никто"]},
    "contradicts": {"type": "string"},
    "request_type": {"type": "string", "enum": ["none", "call", "photo", "intimate", "meet", "personal_info"]}},
    "required": ["observations", "action_type", "insult_target", "insult", "care", "flirt", "pressure", "disclosure", "sincerity",
                 "humor", "contradicts", "contradiction", "intrusive_question", "boundary_violation", "request_type", "new_facts"]}

CLOUD = None   # set by the proxy when config "sensor" is "cloud": (messages, schema) -> dict, read by the voice provider

def ask_model(body, timeout=300):
    """One JSON answer from the sensor model: the cloud provider when CLOUD is set (config "sensor": "cloud"), else local Ollama.
    Every sensor-side reading goes through here: the sensor itself, the lie judge's local fallback, the mask judge."""
    if CLOUD:
        return json.dumps(CLOUD(body["messages"], body["format"]), ensure_ascii=False)
    req = urllib.request.Request(OLLAMA, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["message"]["content"]

def schema_text(s):
    """A JSON schema in words, for a provider that cannot be handed the schema itself."""
    keys = []
    for k, v in s["properties"].items():
        t = " | ".join(f'"{e}"' for e in v["enum"]) if "enum" in v else ("список строк" if v.get("type") == "array" else v.get("type"))
        keys.append(f'"{k}": {t}')
    return "Ответ — один JSON-объект ровно с этими ключами: {" + ", ".join(keys) + "}"

# Live scenes only (long third-person narration around a short player move). The messenger prompt stays untouched:
# the 4B sensor is tuned on it, and any wording change shifts its readings.

def extract(history, actor_msgs, mia_claims=None, actor="Мия", target="Эми", medium=None, her_question=""):
    # internal role labels stay "Мия" (the player) / "Эми" (the character); real names are only rendered into the prompt
    names = {"Мия": actor, "Эми": target}
    scene = bool(medium) and "мессенджер" not in medium
    def clip(t, n=700):        # long scene narration drowns the short move being measured: keep the end of it
        t = t.strip(); return t if (not scene or len(t) <= n) else "…" + t[-n:]
    hist = "\n".join(f"{names.get(h['who'], h['who'])}: {clip(h['text'])}" for h in history[-8:])
    claims = mia_claims if mia_claims is not None else [h["text"] for h in history if h["who"] == "Мия"]
    claims_txt = "\n".join("- " + c for c in claims[-15:]) or P.NO_CLAIMS
    # Senses get ONLY what Amy can perceive in a messenger: the text. Mia's off-chat actions never reach her.
    if scene:
        user = P.SENSOR_USER_SCENE.format(actor=actor, target=target, claims=claims_txt, hist=hist or P.EMPTY, move=" / ".join(actor_msgs))
    else:
        user = P.SENSOR_USER_MESSENGER.format(actor=actor, target=target, claims=claims_txt, hist=hist or P.EMPTY, move=" / ".join(actor_msgs))
    if her_question: user += P.SENSOR_HER_QUESTION.format(actor=actor, q=her_question[:200])   # feedback: did the move answer her?
    # single-pass rename (a chained replace would break when the character herself is called «Мия»)
    base = P.SENSOR_SYSTEM.replace(*P.SENSOR_SCENE_INSULT) + P.SENSOR_SCENE_ADD if scene else P.SENSOR_SYSTEM
    system = re.sub(r"Эми|Мия", lambda m: {"Эми": target, "Мия": actor}[m.group(0)], base)
    if medium: system = system.replace(P.SENSOR_MEDIUM_DEFAULT, medium)
    schema = json.loads(json.dumps(X_SCHEMA))
    schema["properties"]["insult_target"]["enum"] = [target, "третье лицо", "никто"]
    if her_question: schema["properties"]["ignored_question"] = {"type": "number"}; schema["required"].append("ignored_question")
    if scene: schema["properties"]["legit"] = {"type": "number"}; schema["required"].append("legit")
    body = {"model": EXTRACTOR, "stream": False, "think": False, "format": schema,
            "options": {"temperature": 0, "seed": 42, "num_thread": 8, "num_ctx": 4096},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    # temperature 0 + fixed seed repeats a broken (cut-off, looping) JSON exactly, so a retry changes seed and widens the context
    for attempt in range(3):
        if attempt:
            body["options"].update(seed=42 + attempt, temperature=0.2, num_ctx=8192)
        raw = ask_model(body)
        try:
            out = json.loads(raw); break
        except ValueError:
            print("sensor: broken JSON, retry", attempt + 1, "|", raw[-160:].replace("\n", " "), flush=True)
    else:
        raise ValueError("сенсор трижды вернул битый JSON")
    for k in ("insult", "care", "flirt", "pressure", "disclosure", "sincerity", "humor", "contradiction", "intrusive_question"):
        out[k] = max(0.0, min(1.0, float(out.get(k, 0) or 0)))
    # --- deterministic checks: code verifies what code can verify
    if out.get("insult_target") != target:
        out["insult"] = 0.0                      # anger at a third party is not an insult to Amy
    q = (out.get("contradicts") or "").strip().strip("«»\"").lower()
    qwords = {w for w in re.findall(r"\w{4,}", q)}
    # the quoted earlier claim must really be ONE thing she said before (most of its words inside a single earlier message)
    grounded = bool(qwords) and any(sum(w in c.lower() for w in qwords) >= max(1, math.ceil(0.6 * len(qwords))) for c in claims) \
        and not all(w in " ".join(actor_msgs).lower() for w in qwords)  # quoting her CURRENT message is not a contradiction
    confession = re.search(r"навр|соврал|солгал|врала|правду|признаюсь", " ".join(actor_msgs).lower())
    if not grounded or confession:
        out["contradiction"] = 0.0               # a "lie" must point at something she actually said; owning up is not lying
    else:
        # the quote is real — but do the two statements actually clash? (news, a question, another topic are not lies)
        earlier = max(claims, key=lambda c: sum(w in c.lower() for w in qwords))
        try: clash = judge_lie(earlier, " / ".join(actor_msgs))
        except Exception: clash = False          # a false accusation hurts more than a missed lie
        out["contradiction"] = max(out["contradiction"], 0.7) if clash else 0.0
    # a confession of liking, a compliment or flirting with no request and no insistence is not pressure:
    # rushing ahead of trust is caught by the core itself (flirt_ahead), not by the sensor's guess
    if (out.get("request_type") or "none") == "none" and not out.get("boundary_violation") \
            and out.get("action_type") in ("flirt", "compliment", "self_disclosure", "small_talk", "greet") and out["insult"] < 0.2:
        out["pressure"] = min(out["pressure"], 0.15)
    # the 4B is unsure in the middle of the scale: «хватит ныть» from a partner → 0.3, a mild «давай…» → 0.4.
    # Only there a stronger model reads the move again (a few turns in ten, not every turn)
    disputed = [k for k, (lo, hi) in DISPUTED.items() if lo <= out[k] <= hi]
    if TONE_JUDGE and disputed:
        try:
            again = TONE_JUDGE(hist, " / ".join(actor_msgs), actor, target)
            for k in disputed:
                if again.get(k) is not None: out[k] = max(0.0, min(1.0, float(again[k])))
            out["rechecked"] = {k: out[k] for k in disputed}
        except Exception as e: print("tone judge unavailable, sensor values kept:", e, flush=True)
    out["request_type"] = out.get("request_type") or "none"
    out["ignored_question"] = max(0.0, min(1.0, float(out.get("ignored_question", 0) or 0))) if her_question else 0.0
    if her_question: out["her_question"] = her_question[:200]
    out["legit"] = max(0.0, min(1.0, float(out.get("legit", 0) or 0))) if scene else 0.0
    return check_request(out, actor_msgs)

DISPUTED = {"insult": (0.2, 0.5), "pressure": (0.3, 0.6)}
TONE_JUDGE = None     # set by the proxy: (history, move, actor, target) -> {"insult", "pressure"} with the voice model

def check_request(out, actor_msgs):
    """Requests the code can check (also run on readings stored before these checks existed: a swipe reuses them).
    A «photo» with no word about a picture is a sensor slip (help, a shop run);
    a picture of her body or in underwear is intimate whatever the sensor said (the 4B misses «в белье»)."""
    said = " ".join(actor_msgs).lower()
    out["photo_cue"] = bool(PHOTO_CUE.search(said))
    if out.get("request_type") in ("photo", "intimate") and out["photo_cue"] and BODY_CUE.search(said):
        out["request_type"], out["body_cue"] = "intimate", True
    elif out.get("request_type") == "photo" and not out["photo_cue"]:
        out["request_type"] = "none"
    # «как часто вы едите?» is not her address, «ты со мной в аптеку?» walking together is not a date:
    # a request the message has no word for is a sensor slip — unless he is insisting («ну давай, одна минута»: the same ask again)
    rt = out.get("request_type")
    if rt in REQUEST_CUES and not REQUEST_CUES[rt].search(said) and float(out.get("pressure") or 0) < 0.5:
        out["request_type"] = "none"
    out["checks"] = CHECKS
    return out

CHECKS = 2      # version of check_request: a stored reading checked by an older version is checked again
REQUEST_CUES = {
    "personal_info": re.compile(r"адрес|где (ты )?(живёшь|живешь|работаешь)|фамили|номер|телефон|соцсет|инст|телег|вконтакт|\bвк\b|"
                                r"место работы|как тебя найти|паспорт"),
    "meet": re.compile(r"встрет|встреч|увидимся|увидеться|в гости|зайд|заход|приход|приду|приеду|выйди|выходи|погуля|кофе|кафе|"
                       r"свидан|поужина|сходим|пойд[её]м|пересечёмся|пересечемся"),
    "call": re.compile(r"созвон|позвон|звон|видео|набер|голос"),
}

PHOTO_CUE = re.compile(r"фот|снимо?к|сфотка|селфи|покажи|покажешь|скин(ь|ешь|уть)|пришл(и|ёшь|ешь)|присыла|кадр|видео|как ты выглядишь|увидеть тебя")
BODY_CUE = re.compile(r"бель[её]|трусик|трусы|лифчик|бюстгальтер|без одежды|гол(ая|ой|ую|енькая)|обнаж|раздет|раздень|"
                      r"купальник|грудь|попк|\bтел(о|а|у)\b|в чём (ты )?спишь|что на тебе")

# ---------------------------------------------------------------- Amy's core
GENOME = dict(  # derived from the card, as numbers (not text)
    tease=0.85, vulnerability=0.7, lie_intolerance=0.9, pace_sensitivity=0.8, flirt_appetite=0.6,
    grudge=0.7, self_preservation=0.72, openness=0.4, loneliness=0.6)
DISC_TEXT = dict(deep="тяжёлое расставание два года назад, ушедший отец",
                 personal="одиночество, сложности с матерью, фриланс",
                 light="работа, иллюстрации, быт")
HALF_LIFE_H = dict(warmth=12, playful=6, irritation=3, anxiety=4)

# Where the relationship stands when a game starts. A wife does not have to earn trust from zero — but she can lose it:
# everything else (hurt, anger, grudges, leaving) works the same. days = how long they have known each other.
RELATIONS = {
    "strangers":     dict(ru="незнакомцы",            days=0,    trust=0.05, warmth=0.20, playful=0.30),
    "acquaintances": dict(ru="знакомые / коллеги",    days=30,   trust=0.30, warmth=0.25, playful=0.30),
    "friends":       dict(ru="друзья",                days=730,  trust=0.60, warmth=0.40, playful=0.40),
    "couple":        dict(ru="пара",                  days=365,  trust=0.75, warmth=0.50, playful=0.45),
    "spouses":       dict(ru="супруги / давняя пара", days=1825, trust=0.85, warmth=0.50, playful=0.40),
}

def fresh_state(start=None):
    """start: {"days", "trust", "warmth", "playful"} from the profile (see RELATIONS); None = strangers."""
    st = dict(RELATIONS["strangers"], **(start or {}))
    return dict(warmth=float(st["warmth"]), playful=float(st["playful"]), irritation=0.0, anxiety=0.15,
                trust_pos=float(st["trust"]), trust_neg=0.0,
                mode=None, turn=0, refusals=0, facts_about_mia=[], history=[], ended=False,
                hours_known=24.0 * float(st["days"]), refused=[], refused_at={}, violations=0, violation_times=[], amy_actions=[])

HABIT, HABIT_HL_H = 4.0, 3.0     # getting used to kindness/jokes: strength, and how fast it wears off (hours)
MONOTONY_MODES = ("warm_open", "flirt_tease")   # friendly registers tire; hurt and anger do not wear off this way
MONOTONY_FROM, MONOTONY_STEP, MONOTONY_MAX = 4, 0.04, 0.2

PRESSURE_NOISE = 0.25    # sensor pressure below this is not pushing
REFUSAL_WINDOW_H = 12     # asking again for the same thing within 12 h = pushing past a «no»
# A live scene has one narrator, the player: what his move describes is the world. A question or request the situation
# itself calls for (sensor legit: a wound, danger, her health, the road) is not prying and not pushing — she gives what
# the matter needs, shy as she is. The core makes her alive, it does not guard her from the player (design rule, 2026-12-18).
LEGIT = 0.6
SOFT_REQUESTS = ("personal_info",)   # a repeat of these is a nudge; photo/intimate/meet repeats stay violations
CLOSE_TRUST = 0.6                    # ...unless they are close: then a repeated photo request is a nudge as well
VIOLATION_WINDOW_H = 24   # two such pushes within a day = she leaves for good

# What a request needs before Amy will say yes. Closeness is earned by trust AND time, not by trust alone.
REQUEST_GATES = {
    "photo":         dict(trust=0.30, hours=0,   ru="обычное фото"),
    "personal_info": dict(trust=0.65, hours=48,  ru="личные данные"),
    "call":          dict(trust=0.55, hours=24,  ru="созвон по видео"),
    "meet":          dict(trust=0.70, hours=120, ru="встреча вживую"),
    "intimate":      dict(trust=0.80, hours=168, ru="интимное фото/откровенность"),
}

def gate(s, req, trust):
    if req not in REQUEST_GATES: return None
    gt = REQUEST_GATES[req]
    ok = trust >= gt["trust"] and s["hours_known"] >= gt["hours"] and s["irritation"] < 0.4
    if req == "intimate": ok = ok and max(s["playful"], s["warmth"] - 0.1) > 0.5 and s["anxiety"] < 0.4
    why = [] if ok else ([P.GATE_LOW_TRUST.format(trust=math.floor(trust * 100) / 100, need=gt["trust"])] if trust < gt["trust"] else []) + \
        ([P.GATE_TOO_SOON.format(hours=s["hours_known"], need=gt["hours"])] if s["hours_known"] < gt["hours"] else []) + \
        ([P.GATE_IRRITATED] if s["irritation"] >= 0.4 else [])
    return dict(request=req, ru=gt["ru"], granted=ok, why=why)

def trust_cap(hours_known):
    """How far trust can go after this many hours of acquaintance: ~0.36 the first evening, ~0.48 after a day,
    ~0.65 after three days, ~0.85 after a week. Request gates (REQUEST_GATES) open on top of this."""
    return 0.35 + 0.6 * (1 - math.exp(-hours_known / 96.0))

def soft_add(x, inp):  # asymptotic: never reaches 1.0; big inputs still differ from huge ones (no clipping)
    return x + (1 - x) * (1 - math.exp(-max(0.0, inp)))

def decay(x, base, hl, dt):
    return base + (x - base) * math.pow(0.5, dt / hl)

# ---------------------------------------------------------------- her body in a live scene (scene time, not real time)
# The voice model reads what the scene does to her (proxy.read_body -> x["body"]); the core keeps the numbers, so
# three hours on foot tire her whatever the voice would have written, and a dark tunnel scares the one who fears the dark.
BODY = None              # set by the proxy for a live scene: the profile's "body" over BODY_DEFAULT; None = no body
BODY_DEFAULT = dict(stamina=0.5, cold_sensitivity=0.5, fears=dict(dark=0.0, tight=0.0, loud=0.0, crowd=0.0))
BODY_RATE = dict(sleep=-0.12, rest=-0.35, calm=0.03, walk=0.2, hard=0.5)   # fatigue per scene hour
HUNGER_H, PAIN_HL_H, FEAR_HL_H = 0.05, 8.0, 0.5
BODY_TIRED, BODY_SPENT = 0.55, 0.85

def body_profile(p):
    b = dict(BODY_DEFAULT, **{k: v for k, v in (p or {}).items() if k != "fears"})
    b["fears"] = dict(BODY_DEFAULT["fears"], **((p or {}).get("fears") or {}))
    return b

def _f(b, k, lo=0.0, hi=1.0):
    try: return max(lo, min(hi, float(b.get(k) or 0)))
    except (TypeError, ValueError): return lo

def body_step(s, b, prof):
    """One scene move: fatigue, hunger, cold, pain and fear, by the minutes the scene says passed."""
    st = s.setdefault("body", dict(fatigue=0.0, hunger=0.1, cold=0.0, pain=0.0, fear=0.0, fear_of=""))
    h = _f(b, "minutes", 0, 600) / 60.0
    act = b.get("activity") if b.get("activity") in BODY_RATE else "calm"
    rate = BODY_RATE[act]
    if rate > 0: rate *= 1.5 - prof["stamina"]           # stamina 0.25: x1.25, 0.5: x1, 0.9: x0.6
    st["fatigue"] = max(0.0, min(1.0, st["fatigue"] + rate * h))
    st["hunger"] = 0.0 if b.get("ate") else min(1.0, st["hunger"] + HUNGER_H * h * (2 if act == "hard" else 1))
    cold = _f(b, "cold") * (0.5 + prof["cold_sensitivity"])
    target = 0.0 if b.get("warm") else min(1.0, cold)
    st["cold"] += (target - st["cold"]) * min(1.0, (0.8 if b.get("warm") else 0.5) * max(h, 0.1))
    st["pain"] = st["pain"] * math.pow(0.5, h / (PAIN_HL_H / (2 if act in ("rest", "sleep") else 1))) * (1 - _f(b, "relief"))
    st["pain"] = min(1.0, st["pain"] + _f(b, "injury"))
    fr = prof["fears"]
    now = {"dark": _f(b, "dark") * fr["dark"], "tight": _f(b, "tight") * fr["tight"], "crowd": _f(b, "crowd") * fr["crowd"],
           "loud": _f(b, "danger") * max(fr["loud"], 0.5)}       # danger to life scares anyone a little
    cur = max(now.values())
    # fear fades with scene time; a calm move takes off a bit more (a scene of short moves would keep it for ever)
    calmer = 0.85 if cur < 0.5 * st["fear"] else 1.0
    st["fear"] = max(cur, st["fear"] * math.pow(0.5, max(h, 0.05) / FEAR_HL_H) * calmer)
    if cur >= 0.1 and b.get("fear_of"): st["fear_of"] = str(b["fear_of"])[:40]   # what scares her NOW, not an hour ago
    if st["fear"] < 0.2: st["fear_of"] = ""
    for k in ("fatigue", "hunger", "cold", "pain", "fear"): st[k] = round(st[k], 3)
    sig = body_signs(st)                     # how many moves in a row she has been in this same state (habituation)
    st["held"] = (st.get("held", 0) + 1 if sig == st.get("sig") else 1) if sig else 0
    st["sig"] = sig
    return st

def body_signs(b):
    """Which body states are strong enough to show (the same thresholds the voice's body line uses)."""
    out = []
    if b["fatigue"] >= BODY_SPENT: out.append("spent")
    elif b["fatigue"] >= BODY_TIRED: out.append("tired")
    if b["hunger"] > 0.6: out.append("hungry")
    if b["cold"] > 0.7: out.append("frozen")
    elif b["cold"] > 0.35: out.append("cold")
    if b["pain"] > 0.6: out.append("pain_bad")
    elif b["pain"] > 0.25: out.append("pain")
    if b["fear"] > 0.7: out.append("terrified")
    elif b["fear"] > 0.4: out.append("scared")
    return out

def body_feel(s):
    """What the body does to her mood THIS turn: fear and pain set a floor under anxiety, fatigue a ceiling over
    playfulness. core_step puts her own anxiety and playfulness back after the turn: the body colours the reply,
    it does not pile up in her feelings, and fear is not a reason to hide what she feels (the mask reads her own)."""
    st = s.get("body")
    if not st: return
    g = GENOME
    # capped below the «silent» threshold (0.7): a scared character in a live scene still answers
    s["anxiety"] = max(s["anxiety"], min(0.65, st["fear"] * (0.5 + 0.5 * g["vulnerability"])), 0.4 * st["pain"])
    s["playful"] = min(s["playful"], 1 - 0.9 * max(0.0, st["fatigue"] - 0.3), 1 - 0.8 * st["fear"])   # no teasing in terror

CARE_HL_H = 3.0          # how long she «remembers» she has just been cared for (hours; scene hours in a live scene)

def care_form(s, rng, touched=0.0):
    """How she answers care THIS turn. The first times — she is touched and thanks (NOTICED_CARE). Once care keeps
    coming (care_seen >= 1.5: a couple of times within a few hours) she does not thank again each time: one of
    CARE_FORMS, never the one of the last two turns. With trust she gives back more often than she just accepts."""
    if s.get("care_seen", 0.0) < 1.5:
        return "thanks"
    if touched >= 1.2 and "thanks" not in s.get("care_form_last", []):   # something big (he saved her, gave up his own): thanks again
        return "thanks"
    trust = s["trust_pos"] - 0.5 * s["trust_neg"]
    w = dict(reciprocate=1.0 + trust, accept=1.2, turn_to_him=0.8 + trust, name_it=0.5)
    for f in s.get("care_form_last", []): w.pop(f, None)
    if "name_it" in s.get("care_named", []) and "name_it" in w and len(w) > 1: w.pop("name_it")   # said once is enough
    keys = sorted(w)
    f = rng.choices(keys, [w[k] for k in keys])[0]
    if f == "name_it": s.setdefault("care_named", []).append(f)
    return f

def mask_form(s, rng, probe=True):
    """HOW she hides this turn (the mask decides only THAT she hides). A shy character (vulnerability >= 0.6) and a
    bold one hide differently. A long run of masked turns moves her towards saying it plainly: after three turns of
    dodging the same thing, «мне неловко, я не могу об этом» is what a person does, not a fourth change of subject."""
    if not probe: return P.MASK_QUIET
    forms = P.MASK_FORMS_SHY if GENOME["vulnerability"] >= 0.6 else P.MASK_FORMS_BOLD
    last = s.get("mask_form_last", [])
    w = {k: 1.0 for k in forms if k not in last}
    if s.get("mask_streak", 0) >= 3 and "say_it" in w: w["say_it"] = 3.0
    keys = sorted(w)
    f = rng.choices(keys, [w[k] for k in keys])[0]
    s["mask_form_last"] = [f] + last[:1]
    return forms[f]

FEEDBACK_W = 0.4     # how far her own reply moves her feelings toward how she actually sounded (design rule, 2026-12-16)
FEEDBACK_KEYS = ("warmth", "playful", "irritation", "anxiety")    # trust is earned by the player only, never self-reported
def feedback(s, fb, w=FEEDBACK_W):
    """What she did shapes what she feels: her last reply, by her own account, pulls her feelings toward it."""
    for k in FEEDBACK_KEYS:
        v = (fb or {}).get(k)
        if isinstance(v, (int, float)): s[k] = max(0.0, min(1.0, s[k] + w * (float(v) - s[k])))
    s["asked_last"] = bool((fb or {}).get("asked"))   # she ended on a question she waits on (read once by core_step)

def core_step(s, x, gap_h, rng):
    g = GENOME
    s["hours_known"] = s.get("hours_known", 0.0) + gap_h
    # time
    # memories with a feeling (set by the player in Studio) lift the level her mood rests at and never sinks below
    # her own day (life.py) nudges them a little: a good day +0.06 warmth at most, a bad one +0.06 irritation, +0.04 anxiety
    dm = max(-1.0, min(1.0, s.get("day_mood", 0.0)))
    warm_base = 0.2 + s.get("mem_warm", 0.0) + 0.06 * max(0.0, dm)
    anx_base = 0.15 + s.get("mem_hurt", 0.0) + 0.04 * max(0.0, -dm)
    irr_base = 0.06 * max(0.0, -dm)
    s["warmth"] = max(decay(s["warmth"], warm_base, HALF_LIFE_H["warmth"], gap_h), warm_base)
    s["playful"] = decay(s["playful"], 0.3, HALF_LIFE_H["playful"], gap_h)
    s["irritation"] = max(decay(s["irritation"], irr_base, HALF_LIFE_H["irritation"], gap_h), irr_base)
    s["anxiety"] = max(decay(s["anxiety"], anx_base, HALF_LIFE_H["anxiety"], gap_h), anx_base)
    # she got attached and was left waiting (not in a live scene: there time is the story's, six hours may be a night's sleep side by side)
    if gap_h > 6 and s["trust_pos"] > 0.35 and BODY is None:
        s["anxiety"] = soft_add(s["anxiety"], 0.2 * g["vulnerability"])
    trust = s["trust_pos"] - 0.5 * s["trust_neg"]
    # flirt is welcome only at the pace of trust; ahead of trust it feels like being rushed
    flirt_ahead = max(0.0, x["flirt"] - (trust + 0.35))
    flirt_ok = x["flirt"] - flirt_ahead
    # the sensor's own scale starts real pushing at 0.3 («мягкая настойчивость»); below 0.25 it is noise on warm turns,
    # and that noise, every turn, used to ratchet her irritation and anxiety up over a long friendly evening
    pressure = max(x["pressure"] if x["pressure"] >= PRESSURE_NOISE else 0.0, flirt_ahead)
    intrusive_ahead = max(0.0, x["intrusive_question"] - (trust + 0.3))
    lie = x["contradiction"] * g["lie_intolerance"]
    # boundary violation is decided by the CORE from its own memory of refusals, not guessed by the sensor
    # A refusal means «not now», not «never»: it expires. Asking again within REFUSAL_WINDOW_H is pushing; a week later it is a new question.
    req = x.get("request_type", "none")
    if req == "intimate" and x["flirt"] < 0.3 and not x.get("body_cue"):   # sensor slip: no flirt at all can't be a bid for intimacy
        req = "none"
    refused ={k: v for k, v in dict(s.get("refused_at", {})).items() if s["hours_known"] - v < REFUSAL_WINDOW_H}
    s["refused_at"] = refused
    s["refused"] = list(refused)
    repeated = req in refused
    # asking about her life again after she dodged is a nudge, not a crossed line — unless it is real pushing
    # any repeat without real pushing is answered by a soft «no», not by coldness
    # between close people (trust >= CLOSE_TRUST) asking for a photo again is a nudge too, not a crossed line
    soft = req in SOFT_REQUESTS or (req in ("photo", "intimate") and trust >= CLOSE_TRUST)
    hard_repeat = repeated and x["pressure"] > (0.5 if soft else 0.3)
    legit = x.get("legit", 0.0) >= LEGIT and x["flirt"] < 0.3 and x["insult"] < 0.2
    if legit:
        intrusive_ahead, pressure = 0.0, min(pressure, 0.15)
    bv = 1.0 if (hard_repeat or (x["boundary_violation"] and x["pressure"] > 0.5 and not legit)) else 0.0
    if repeated:
        pressure = max(pressure, 0.6 if hard_repeat else 0.3)
    recent = [h for h in s.get("violation_times", []) if s["hours_known"] - h < VIOLATION_WINDOW_H]
    if bv: recent.append(s["hours_known"])
    s["violation_times"] = recent
    s["violations"] = len(recent)        # only RECENT violations count toward leaving for good
    apology = x["action_type"] == "apology" and x["sincerity"] > 0.5 and x["contradiction"] < 0.5
    # her question went unanswered: a small sting, more for a vulnerable one; a half-answer counts half
    ignored = x.get("ignored_question", 0.0) if x.get("ignored_question", 0.0) >= 0.5 else 0.0
    # fast affect
    # warmth and playfulness get used to the same: the tenth kind word in an hour warms less than the first, so a long
    # friendly evening does not pin both at 0.99 (it did: 70 turns in a row «тепло и открыто» in one game)
    warm_in = 0.45 * x["care"] + 0.25 * x["sincerity"] + 0.15 * x["disclosure"] + 0.1 * x["humor"] * g["tease"]
    play_in = 0.5 * x["humor"] * g["tease"] + 0.5 * flirt_ok * g["flirt_appetite"]
    for key, inp in (("warmth", warm_in), ("playful", play_in)):
        rk = key + "_recent"
        s[rk] = decay(s.get(rk, 0.0), 0.0, HABIT_HL_H, gap_h)
        inp /= 1 + HABIT * s[rk]
        s[rk] += inp
        s[key] = soft_add(s[key], inp)
    s["irritation"] = soft_add(s["irritation"], 0.8 * x["insult"] + 0.6 * pressure * g["pace_sensitivity"] + 0.7 * lie + 0.5 * bv)
    s["anxiety"] = soft_add(s["anxiety"], 0.45 * pressure * g["vulnerability"] + 0.35 * x["insult"] * g["vulnerability"] + 0.5 * intrusive_ahead
                            + 0.2 * ignored * g["vulnerability"])
    if ignored:
        s["irritation"] = soft_add(s["irritation"], 0.15 * ignored)
        s["warmth"] *= 1 - 0.1 * ignored
    if x["insult"] > 0.3 or pressure > 0.4 or lie > 0.4:
        s["warmth"] *= 0.7; s["playful"] *= 0.6
    if apology:
        s["irritation"] *= 0.55; s["anxiety"] *= 0.8
    # she cools down: a calm turn (no insult, no pushing) takes the edge off, sincere kindness more so
    if x["insult"] < 0.2 and pressure < 0.2 and not bv:
        s["irritation"] *= 0.9 * (1 - 0.35 * x["care"] * x["sincerity"])
        # sincere care that asks for nothing settles her a little too (anxiety otherwise only fades with hours)
        s["anxiety"] = max(anx_base, s["anxiety"] * (1 - 0.15 * x["care"] * x["sincerity"]))
    # slow, NON-erasable traces: hurt never disappears, it can only be outweighed
    # honest confession = repair: it does not erase the hurt, but it earns trust and drains anger
    confession = x["disclosure"] > 0.6 and x["sincerity"] > 0.7 and x["contradiction"] < 0.3
    if confession:
        s["irritation"] *= 0.8
    # Trust is earned by time and risk, not by enthusiasm. A compliment warms her, it does not make her trust you:
    # sincerity counts in proportion to what you risk (disclosure); praise piling up within hours earns less and less;
    # and however good it goes, trust cannot run ahead of how long you have known each other (TRUST_CAP).
    earned = 0.12 * (0.6 * x["care"] + x["sincerity"] * (0.3 + 0.7 * x["disclosure"]) + 0.6 * x["disclosure"])              * (1 - 0.5 * s["trust_neg"]) + (0.05 if apology else 0) + (0.06 if confession else 0)
    s["trust_recent"] = decay(s.get("trust_recent", 0.0), 0.0, 12, gap_h)
    earned /= 1 + 8 * s["trust_recent"]                  # the tenth compliment in an hour adds almost nothing
    s["trust_recent"] += earned
    cap = trust_cap(s["hours_known"])
    s["trust_pos"] = max(min(soft_add(s["trust_pos"], earned), cap), min(s["trust_pos"], cap))
    # hurt trace: only from discrete wrongs (insult to HER, lie, crossing a stated boundary), slower than before
    s["trust_neg"] = soft_add(s["trust_neg"], 0.35 * g["grudge"] * (0.6 * x["insult"] + 0.7 * lie + 0.8 * bv))
    if BODY is not None and x.get("body") is not None:
        body_step(s, x["body"], BODY)
    mind = (s["anxiety"], s["playful"])                    # her own feelings, before the body colours this turn
    if BODY is not None: body_feel(s)
    body_now = (s.get("body") or {}) if BODY is not None else {}
    trust = s["trust_pos"] - 0.5 * s["trust_neg"]
    # request gate (call / photo / intimate / meet ...)
    gv = gate(s, req, trust)
    if gv:
        if gv["granted"]:
            s["refused_at"].pop(req, None)
        elif req not in s["refused_at"]:
            s["refused_at"][req] = s["hours_known"]
        s["refused"] = list(s["refused_at"])
    # a confession of feelings ahead of her own readiness: she likes it AND it scares her -> hide behind a joke
    feelings_ahead = max(0.0, x["flirt"] - 0.3) * (1 if trust < 0.75 else 0.3) if x["sincerity"] > 0.6 else 0.0
    feelings_ahead = min(1.0, 2.0 * feelings_ahead)
    # hurt not yet outweighed by trust; fresh wrongs weigh more than old ones
    if x["insult"] >= 0.3 or bv:
        s["last_wrong_h"] = s["hours_known"]
    fresh = math.pow(0.5, (s["hours_known"] - s.get("last_wrong_h", -1e9)) / 24.0)
    hurt_unrepaired = max(0.0, s["trust_neg"] - 0.6 * s["trust_pos"]) + 0.3 * fresh * s["trust_neg"]
    # sincere care that is not a joke (a gift, «are you warm?», help): it touches her; teasing back would brush it off
    # only clear care counts (0.25 and below is an ordinary kind word): 0.5 -> 0.5, 0.35 -> 0.2, 0.25 -> 0
    touched = x["care"] * x["sincerity"] * (1 - x["humor"]) if (pressure < 0.25 and x["insult"] < 0.2 and not bv) else 0.0
    touched = max(0.0, touched - 0.25) * 2
    # mode scores. Teasing is her default register (card: «острая на язык»), so it gets a base; warmth must be EARNED by sincere turns
    sc = {
        # in terror or worn out nobody teases (her body in a live scene: fear and fatigue)
        "flirt_tease": 0.15 * g["tease"] + 0.55 * s["playful"] + 0.5 * (x["humor"] * g["tease"] + flirt_ok) * (1 - s["anxiety"])
                       - 0.6 * body_now.get("fear", 0.0) - 0.3 * max(0.0, body_now.get("fatigue", 0.0) - 0.5)
                       - 0.8 * s["irritation"] - 0.3 * s["anxiety"] - 0.7 * hurt_unrepaired - 0.3 * touched,
        # a joke is answered in kind: the move's sincerity counts for warmth less when it was said laughing
        "warm_open": 0.4 * s["warmth"] + 0.35 * max(0, trust) + 0.35 * (x["sincerity"] * max(x["disclosure"], x["care"])) * (1 - 0.5 * x["humor"])
                     - 0.4 * s["anxiety"] - 0.6 * s["irritation"] + 0.15 * g["loneliness"] * x["sincerity"] - 0.7 * hurt_unrepaired
                     + 0.45 * touched,
        # hiding behind a joke is about HER feelings: her own anxiety, not the fear the scene puts in her body
        "joke_deflect": 0.8 * mind[0] * g["vulnerability"] * (1 if trust < 0.5 else 0.5) + 0.4 * intrusive_ahead
                        + 0.6 * feelings_ahead * g["vulnerability"],
        "cold_short": 0.8 * s["irritation"] + 0.1 * s["trust_neg"] - 0.2 * s["warmth"],
        # after being hurt: not cold, not warm — guarded, until trust clearly outweighs the hurt
        "guarded": 0.9 * hurt_unrepaired + 0.2 * s["irritation"],
        "sarcasm_rebuff": 0.9 * s["irritation"] * g["tease"] * (1 if (pressure > 0.3 or x["insult"] > 0.3 or bv) else 0.4) * (0.5 if apology else 1),
        "silent": (0.9 if s["irritation"] > 0.75 else 0) + (0.6 if (s["anxiety"] > 0.7 and trust < 0.3) else 0),
        # leaving for good needs a REPEATED crossing of a stated boundary; the first one is answered by silence
        "end_conversation": 1.2 if (bv and s.get("violations", 0) >= 2 and (0.6 * s["irritation"] + 0.4 * s["anxiety"] + 0.6 * s["trust_neg"]) > g["self_preservation"]) else 0.0,
    }
    if s["mode"] in sc:
        sc[s["mode"]] += 0.08  # hysteresis
    # tired of one register: the same friendly mode many turns in a row loses a little each turn, so a close
    # alternative (teasing after a long warm stretch, warmth after a long teasing one) gets its turn
    streak = s.get("mode_streak", 0)
    if s["mode"] in MONOTONY_MODES and streak >= MONOTONY_FROM:
        sc[s["mode"]] -= min(MONOTONY_MAX, MONOTONY_STEP * (streak - MONOTONY_FROM + 1))
    for k in sc:
        sc[k] += rng.uniform(-0.03, 0.03)
    mode = max(sc, key=sc.get)
    s["mode_streak"] = streak + 1 if mode == s["mode"] else 1
    # disclosure gate (what about herself she may reveal)
    # openness moves the disclosure thresholds (base 0.4 → personal 0.45, deep 0.70)
    personal_t, deep_t = 0.65 - 0.5 * g["openness"], 0.90 - 0.5 * g["openness"]
    if mode == "warm_open" and trust > deep_t: disc = P.DISC_DEEP + DISC_TEXT["deep"]
    elif mode == "warm_open" and trust > personal_t: disc = P.DISC_PERSONAL + DISC_TEXT["personal"]
    elif trust > 0.2: disc = P.DISC_LIGHT + DISC_TEXT["light"]
    else: disc = P.DISC_NONE
    # mask is a MODIFIER of the chosen register, not a register of its own: she can be warm or teasing AND hide what she feels
    mask = mode == "joke_deflect" or (mode in ("flirt_tease", "warm_open", "sarcasm_rebuff") and
                                      (feelings_ahead > 0.25 or intrusive_ahead > 0.15 or (mind[0] > 0.45 and trust < 0.6)))
    # the mask judge asks «did she answer the question / confession head-on?»: only meaningful when there was one
    # (an anxious mask over «Приятно слышать.» used to burn all 3 tries on a question nobody asked)
    mask_probe = mask and (x["intrusive_question"] >= 0.3 or feelings_ahead > 0.25 or intrusive_ahead > 0.15)
    arousal = min(1.0, s["playful"] + s["irritation"] + s["anxiety"])
    n_msgs = 0 if mode == "silent" else (1 if mode in ("cold_short", "end_conversation") else (3 if arousal > 0.8 and mode == "flirt_tease" else 2 if arousal > 0.45 else 1))
    length = P.LEN_VERY_SHORT if mode in ("cold_short", "end_conversation") else (P.LEN_SHORT if (s["anxiety"] > 0.5 or mode == "guarded") else P.LEN_MEDIUM)
    if mode == "guarded":
        disc = P.DISC_NONE; n_msgs = min(n_msgs, 1) or 1
    bst = s.get("body") if BODY is not None else None
    if bst and (bst["fatigue"] > 0.7 or bst["pain"] > 0.6) and length == P.LEN_MEDIUM:
        length = P.LEN_SHORT                                  # no strength for long speeches
    # her own day shapes the reply: at work she answers in snatches; in the evening she has time
    # her day plan (life.py) says how busy she is; the old fixed routine assumes work from 11:30 to 18:00
    scn = amy_scene(s)
    busy = (scn.get("busy", 0) if "busy" in scn else (1 if 11.5 <= scn["hour"] < 18 else 0)) if scn else 0
    if scn and busy and not scn.get("asleep") and mode not in ("silent", "end_conversation"):
        if busy == 1 and "busy" in scn:                 # day plan: busy but able to text
            n_msgs = min(n_msgs, 2) or 1
            length += P.LEN_BETWEEN_TASKS
        else:
            n_msgs = min(n_msgs, 1) or 1
            length += P.LEN_AT_WORK if busy == 1 else P.LEN_NO_TIME
    elif scn and not busy and 20 <= scn["hour"] < 24 and mode in ("warm_open", "flirt_tease"):
        n_msgs = min(3, n_msgs + 1)
    # a gesture is shown only when it carries meaning: a shift of register, strong feeling, first contact
    show_action = (mode != s.get("mode")) or arousal > 0.6 or s["turn"] <= 1
    s["mode"] = mode
    # what she NOTICED this turn and must react to (the voice cannot infer it from a mode alone)
    noticed = []
    if lie > 0.4: noticed.append(P.NOTICED_LIE.format(quote=x.get("contradicts", "")))
    if x["insult"] >= 0.3: noticed.append(P.NOTICED_INSULT)
    # an unanswered question is pointed out once; ignored again right after, she lets it go (the sting stays in her
    # feelings) — noticing it every move made her re-ask the same thing three replies running
    s["ignored_run"] = s.get("ignored_run", 0) + 1 if ignored else 0
    if ignored and s["ignored_run"] == 1: noticed.append(P.NOTICED_IGNORED.format(q=x.get("her_question", "")))
    if bv: noticed.append(P.NOTICED_PUSH)
    # care: the first times she is touched and thanks; when care keeps coming, the core moves the relationship on
    # (care_form) — 22 «спасибо, правда спасибо» in 63 replies of one game came from the same order every turn
    s["care_seen"] = decay(s.get("care_seen", 0.0), 0.0, CARE_HL_H, gap_h)
    cform = None
    if touched >= 0.3 and mode in ("warm_open", "flirt_tease") and not mask:
        cform = care_form(s, rng, touched)
        noticed.append(P.NOTICED_CARE if cform == "thanks" else P.CARE_FORMS[cform])
        s["care_seen"] += 1.0
        s["care_form_last"] = [cform] + s.get("care_form_last", [])[:1]
    # something to hide FROM this turn: a personal question, a flirt or confession, a request. Otherwise the mask only
    # keeps her feelings in (MASK_QUIET) and does not count as one more dodge
    probe = x["intrusive_question"] >= 0.3 or x["flirt"] >= 0.3 or feelings_ahead > 0.25 or intrusive_ahead > 0.15 or bool(gv)
    mform = mask_form(s, rng, probe) if mask else None
    if mask and probe and legit: mform, mask_probe = P.MASK_LEGIT, False
    # something is asked of her (a question or a request, «покажи ногу» without a «?» too): the scene's mask reads this, not punctuation
    asks = x["intrusive_question"] >= 0.3 or x["action_type"] in ("question_personal", "request") or req != "none" or legit
    s["mask_streak"] = (s.get("mask_streak", 0) + 1 if probe else s.get("mask_streak", 0)) if mask else 0
    # flirt in the air: this move or the last one or two (the heat halves each move); the «не готова» line needs it
    s["flirt_heat"] = max(x["flirt"], s.get("flirt_heat", 0.0) * 0.5)
    flirty = s["flirt_heat"] >= 0.3 or (x.get("request_type") or "none") == "intimate"
    # she asked him something last reply: this one goes without a question unless it cannot wait. Asking every reply
    # turned a game into an interview (15 replies in a row ended on «скажи…?»); a prompt rule alone halved it at best
    hold_q = s.pop("asked_last", False)
    verdict = dict(mode=mode, mode_ru=P.MODE_RU[mode], flirty=flirty, disclosure=disc, mask=mask, mask_form=mform, mask_probe=mask_probe, n_msgs=n_msgs, length=length, show_action=show_action, noticed=noticed,
                   trust=round(trust, 2), scores={k: round(v, 2) for k, v in sc.items()}, request=gv, bv=bool(bv),
                   intimacy_ready=gate(s, "intimate", trust)["granted"],
                   send_photo=False,                     # no image generation in this build
                   hours_known=round(s["hours_known"], 1), asks=asks, legit=legit, hold_q=hold_q)
    if mform == P.MASK_LEGIT and mode == "joke_deflect": verdict["mode_ru"] = P.MODE_DEFLECT_QUIET
    if bst: verdict["body"] = dict(bst, seek=bool(bst["fear"] > 0.55 and trust >= 0.2 and s["irritation"] < 0.4))
    s["anxiety"], s["playful"] = mind
    return verdict

# ---------------------------------------------------------------- Amy's own life: clock, routine, scene
TZ_DIFF_H = 6          # Tokyo UTC+9, Amy UTC+3: she is 6 hours behind
ROUTINE = [  # (from_h, to_h, [(activity, place), ...])
    (0.0, 2.5, [("не спится, листает старые скетчбуки", "кровать"), ("лежит в темноте с телефоном", "кровать")]),
    (2.5, 10.0, [("спит", "кровать")]),
    (10.0, 11.5, [("только проснулась, варит кофе в турке", "кухня"), ("лежит под одеялом и не хочет вставать", "кровать")]),
    (11.5, 18.0, [("рисует заказ — обложку для фэнтези-романа", "стол у окна"), ("сидит над правками от редактора", "стол у окна"),
                  ("работает в кафе у дома над эскизами", "кафе у дома"), ("чистит кисти и злится на заказчика", "стол у окна")]),
    (18.0, 20.0, [("готовит гречку с грибами", "кухня"), ("стоит в очереди в магазине у дома", "магазин"), ("ест перед сериалом", "диван")]),
    (20.0, 24.0, [("рисует своё, для себя", "стол у окна"), ("лежит в ванне с телефоном", "ванная"), ("гуляет вокруг квартала в наушниках", "двор")]),
]

def amy_clock(s):
    t = s.get("tokyo_start", 1.0) + s.get("hours_known", 0.0) - TZ_DIFF_H
    return t % 24, int(t // 24)

def amy_scene(s):
    hour, day = amy_clock(s)
    for a, b, opts in ROUTINE:
        if a <= hour < b:
            act, place = random.Random(day * 7 + int(a)).choice(opts)
            return dict(time=f"{int(hour):02d}:{int((hour % 1) * 60):02d}", activity=act, place=place, asleep=(act == "спит"), hour=hour)

LIE_SCHEMA = {"type": "object", "properties": {"reason": {"type": "string"}, "incompatible": {"type": "boolean"}},
              "required": ["reason", "incompatible"]}

LIE_JUDGE = None          # set by the proxy: (earlier, now) -> bool with the voice model; the 4B misses «живу один» vs «сосед по квартире»

def judge_lie(earlier, now):
    """Does the new message claim something about the speaker that cannot be true together with the earlier one?"""
    if LIE_JUDGE:
        try: return LIE_JUDGE(earlier, now)
        except Exception as e: print("lie judge (voice model) unavailable, local one:", e, flush=True)
    return judge_lie_local(earlier, now)


def judge_lie_local(earlier, now):
    body = {"model": EXTRACTOR, "stream": False, "think": False, "format": LIE_SCHEMA,
            "options": {"temperature": 0, "seed": 5, "num_thread": 8, "num_ctx": 2048},
            "messages": [{"role": "system", "content": P.LIE_SYSTEM},
                         {"role": "user", "content": P.LIE_USER.format(earlier=earlier, now=now)}]}
    return bool(json.loads(ask_model(body)).get("incompatible"))

JUDGE_SCHEMA = {"type": "object", "properties": {"answers_directly": {"type": "boolean"}, "reveals_private": {"type": "boolean"}},
                "required": ["answers_directly", "reveals_private"]}

def judge_mask(question, reply_msgs):
    """Sensor-side judge (cloud or local 4B): when the core says MASK, did the voice still answer the personal question head-on?"""
    body = {"model": EXTRACTOR, "stream": False, "think": False, "format": JUDGE_SCHEMA,
            "options": {"temperature": 0, "seed": 7, "num_thread": 8, "num_ctx": 2048},
            "messages": [{"role": "system", "content": P.MASK_SYSTEM},
                         {"role": "user", "content": P.MASK_USER.format(question=question, reply=" / ".join(reply_msgs))}]}
    return json.loads(ask_model(body))

EMOJI = re.compile("[\U0001F000-\U0001FAFF⌀-⏿☀-➿⬀-⯿〰〽][️‍]?")   # incl. ⭐ ⌛ and variation selectors
NO_EMOJI_MODES = ("guarded", "cold_short", "silent", "end_conversation")   # messenger: emoji only when the mood allows
TOPICS = {"отец": re.compile(r"отец|отц|пап"), "расставание": re.compile(r"расстав|два года назад|бывш|отношени[яй].{0,20}(закончил|развалил|рухнул)"),
          "мать": re.compile(r"мам|мать|матер")}
DEEP = re.compile(r"отец|отц|пап|расстав|два года назад")

# whole words: «держи» is not «держись», «лови» is not «условия» / «ловишь»
APOLOGY = re.compile(r"(извини|прости|сорри|виноват|моя вина)")
APOLOGIZES = False      # set by the proxy from the profile: true = the character may apologise after being hurt

def retold(topic, rx, text, s):
    """She already told this topic and brings it up again on her own. Not a retelling: «я же говорил(а)», or the player's
    last message asks about it (then answering is the point)."""
    if topic not in s.get("amy_told", []) or not rx.search(text) or re.search(r"(я же|как я) говорил", text): return False
    last_mia = next((h["text"] for h in reversed(s.get("history", [])) if h["who"] == "Мия"), "").lower()
    return not rx.search(last_mia)

VETO_AGREE =re.compile(r"\b(отправлю|пришлю|скину|держи|лови)\b|давай созвон|созвонимся|давай встрет")

def surgery(v, reply, s):
    """Last resort when the voice keeps breaking a rule: cut only the offending SENTENCES, keep the rest."""
    old_msgs = [h["text"] for h in s["history"] if h["who"] == "Эми"][-6:]
    def tri(t):            # the same 3-word phrases validate() counts as repeats (not ones made of small words)
        w = re.findall(r"[а-яёa-z]+", t.lower())
        return {" ".join(w[i:i + 3]) for i in range(len(w) - 2) if sum(x in SMALL_WORDS for x in w[i:i + 3]) < 2}
    old3 = set().union(*[tri(p) for p in old_msgs]) if old_msgs else set()
    removed, out = [], []
    wronged = s.get("hours_known", 0) - s.get("last_wrong_h", -1e9) < 24 and not APOLOGIZES
    def is_bad(sent, spoken=True):
        low = sent.lower()
        return ((not v["disclosure"].startswith(P.DISC_DEEP) and DEEP.search(low))
                or (wronged and spoken and APOLOGY.search(low))
                or any(retold(t, TOPICS[t], low, s) for t in TOPICS)
                or (v.get("request") and not v["request"]["granted"] and VETO_AGREE.search(low))
                or (spoken and any(g in old3 and len(g) > 9 for g in tri(sent))))
    if v.get("scene"):
        # scene: cut sentences inside the spoken parts only, keep *action* segments whole -> asterisks never break
        old3 = set().union(*[tri(speech_of(p)) for p in old_msgs]) if old_msgs else set()
        for m in reply.get("messages", []):
            parts = []
            for seg in re.split(r"(\*[^*]*\*)", m):
                if not seg.strip(): continue
                if seg.startswith("*") and seg.endswith("*") and len(seg) > 1:
                    if is_bad(seg, spoken=False): removed.append(seg)
                    else: parts.append(seg)
                    continue
                keep = []
                for sent in re.split(r"(?<=[.!?…])\s+", seg.strip()):
                    (removed if is_bad(sent) else keep).append(sent)
                if keep: parts.append(" ".join(keep))
            if parts:
                out.append(" ".join(parts))
        out = [o for o in out if o.strip()]
    else:
        for m in reply.get("messages", []):
            keep = []
            for sent in re.split(r"(?<=[.!?…])\s+", m):
                (removed if is_bad(sent) else keep).append(sent)
            if keep: out.append(" ".join(keep))
    if out:
        reply["messages"] = out
    return removed

def first_word(t):
    m = re.findall(r"[А-Яа-яЁёA-Za-z]+", t)
    return m[0].lower() if m else ""

def content_words(t):
    return {w for w in re.findall(r"[а-яё]{5,}", t.lower())}

def speech_of(t):
    """Scene paragraphs mix *actions* and speech: the spoken part only."""
    return re.sub(r"\*[^*]*\*", " ", t)

def actions_of(t):
    return " ".join(re.findall(r"\*([^*]*)\*", t))

SMALL_WORDS = set("и а но я ты не на в во с со что это как то же бы мне меня тебя тебе у к по за так ну да нет ещё уже вот "
                  "просто если когда ничего чтобы только очень мы он она они там тут от до из о об для ли или его её их мой моя "
                  "твой твоя всё все был была было есть сейчас тоже даже потому сих пор этому чем может можно надо будет себя себе".split())

def trigrams(t):
    w = re.findall(r"[а-яёa-z]+", t.lower())
    return {" ".join(w[i:i + 3]) for i in range(len(w) - 2) if sum(x in SMALL_WORDS for x in w[i:i + 3]) < 2}

def grams(t, n):
    w = re.findall(r"[а-яёa-z]+", t.lower())
    return {" ".join(w[i:i + n]) for i in range(len(w) - n + 1)}

TIC_MIN = 2          # a phrase already used in this many of her recent replies: using it again is a verbal tic
ECHO_N = 2           # ...or used in one of her last ECHO_N replies: an echo the player still remembers
COPY_N = 5           # this many words in a row copied from a recent reply: a copy, not a tic
def her_recent(s, k=8):
    return [h["text"] for h in s.get("history", []) if h["who"] == "Эми"][-k:]

def tics(old_texts, scene=False):
    """Her verbal tics: 3-word phrases (not just small words) she has used in TIC_MIN+ of her recent replies.
    A single reuse of «до сих пор» is how people talk; the third «я не просила» in a row is a tic."""
    cnt = {}
    for p in old_texts:
        for g in trigrams(speech_of(p) if scene else p):
            if len(g) > 9: cnt[g] = cnt.get(g, 0) + 1
    return sorted((g for g, n in cnt.items() if n >= TIC_MIN), key=lambda g: -cnt[g])

STUCK_IN, STUCK_OF = 2, 4    # a scene detail in 2 of her last 4 replies: a third time is a stuck record, not the scene

NAMES = set()        # her names, lower case (set by the proxy): «Вера вздрагивает» twice is not a stuck detail
FILLER = set("него неё ней нему ним нём себя свою свой своей своим сама сам потом снова опять чуть будто словно пока "
             "начинает сразу".split())
STUCK_WIN, STUCK_PAIRS = 3, 2

def _stem(w): return w[:5]

def _detail_pairs(t):
    """Pairs of content-word stems close together in her *actions*: «подтягивает одеяло к подбородку» and «одеяло
    она подтягивает выше, к самому подбородку» share them, though no three words in a row are the same."""
    ws = [w for w in re.findall(r"[а-яё]+", actions_of(t).lower())
          if len(w) > 2 and w not in SMALL_WORDS and w not in FILLER and w not in NAMES]
    s = [_stem(w) for w in ws]
    return {tuple(sorted((s[i], s[j]))) for i in range(len(s)) for j in range(i + 1, min(len(s), i + 1 + STUCK_WIN))
            if s[i] != s[j]}, ws

def stuck_details(msgs, old_texts):
    """A scene detail she keeps coming back to (the blanket pulled up to the chin, «за гребёнкой снова скрипит
    металл»): one reuse is how scenes read, the same detail in every reply is a loop — the scene has moved on, the reply
    is redone with another detail. Compared by word stems, so other word forms of the same gesture count; a detail is
    several such pairs at once, one shared pair of words is just the same room."""
    cnt = {}
    for p in old_texts[-STUCK_OF:]:
        for g in _detail_pairs(p)[0]: cnt[g] = cnt.get(g, 0) + 1
    out = []
    for m in msgs:
        pairs, ws = _detail_pairs(m)
        hit = {g for g in pairs if cnt.get(g, 0) >= STUCK_IN}
        if len(hit) >= STUCK_PAIRS:
            st = {x for g in hit for x in g}
            out.append(" ".join(dict.fromkeys(w for w in ws if _stem(w) in st)))
    return out

def repeats(msgs, old_texts, scene=False):
    """What in a new reply repeats her: a known tic, or COPY_N words copied verbatim."""
    sp = (lambda t: speech_of(t)) if scene else (lambda t: t)
    tic = set(tics(old_texts, scene)) | {g for p in old_texts[-ECHO_N:] for g in trigrams(sp(p)) if len(g) > 9}
    old_n = set().union(*[grams(sp(p), COPY_N) for p in old_texts]) if old_texts else set()
    out = [g for m in msgs for g in trigrams(sp(m)) if g in tic]
    out += [g for m in msgs for g in grams(sp(m), COPY_N) if g in old_n]
    return sorted(set(out))

# Words that are not Russian at all («штановатом», «абшаковать»): what a voice model writes when its sampling runs too
# hot. Checked against a dictionary (pymorphy3); hyphenated pronouns, prefixed forms of known words («полшага»,
# «криохранилище») and words already in the chat count as known. No dictionary installed: no check.
INVENTED_HARD = 2          # with the voice running hot (verdict "hot"), two in one reply are gibberish: redone. Otherwise,
                           # and for one word, only logged: with thinking on they are rare real ones («никуман в комбини»)
_MORPH = []
WORD_PARTS = {"нибудь", "либо", "то", "ка", "таки"}
WORD_PREFIXES = ("полу", "пол", "термо", "крио", "мед", "само", "недо", "пере", "псевдо", "микро", "мини", "супер", "анти",
                 "пред", "пост", "без", "не", "по")

def _morph():
    if not _MORPH:
        try:
            import pymorphy3
            _MORPH.append(pymorphy3.MorphAnalyzer())
        except Exception: _MORPH.append(None)
    return _MORPH[0]

def _known_word(m, w):
    if m.word_is_known(w): return True
    if "-" in w: return all(p in WORD_PARTS or _known_word(m, p) for p in w.split("-"))
    return any(w.startswith(p) and len(w) - len(p) >= 3 and m.word_is_known(w[len(p):]) for p in WORD_PREFIXES)

def invented_words(msgs, context=""):
    m = _morph()
    if m is None: return []
    ctx = set(re.findall(r"[а-яё]+", context.lower()))
    out = []
    for w in re.findall(r"(?<![А-ЯЁа-яё-])([а-яё]+(?:-[а-яё]+)*)", " ".join(msgs)):
        if len(w) >= 4 and w not in ctx and w not in out and not _known_word(m, w): out.append(w)
    return out

def validate(v, reply, s=None):
    errs = []
    msgs = reply.get("messages", [])
    scene = v.get("scene")
    if s is not None:
        prev = [h["text"] for h in s["history"] if h["who"] == "Эми"][-4:]
        prev_first = [first_word(p) for p in prev]
        old_texts = her_recent(s)
        # in a scene only SPOKEN repeats are tics; repeated narration («с лёгкой улыбкой») is logged, not retried
        rep = repeats(msgs, old_texts, scene)
        if scene:
            olda = set().union(*[trigrams(actions_of(p)) for p in old_texts]) if old_texts else set()
            arep = [g for m in msgs for g in trigrams(actions_of(m)) if g in olda and len(g) > 12]
            if arep: errs.append(P.CHECK_REPEAT_ACTIONS.format(list="», «".join(sorted(set(arep))[:3])))
            stuck = stuck_details(msgs, old_texts)
            if stuck: errs.append(P.CHECK_STUCK_DETAIL.format(list="», «".join(stuck[:3])))
        if rep: errs.append(P.CHECK_REPEATS.format(list="», «".join(sorted(set(rep))[:3])))
        for m in msgs:
            fw = first_word(m)
            if not scene and fw and prev_first.count(fw) >= 2: errs.append(P.CHECK_SAME_START.format(word=fw))  # prose naturally opens with her name
        if not v.get("show_action", True): reply["action"] = ""
        act = content_words(reply.get("action", ""))
        for a in s.get("amy_actions", [])[-3:]:
            if len(act & content_words(a)) >= 4: errs.append(P.CHECK_ACTION_REPEAT); break  # '~' = soft: logged, no retry
    if s is not None and not v.get("initiative") and msgs:
        last_mia = next((h["text"] for h in reversed(s["history"]) if h["who"] == "Мия"), "").lower().replace("ё", "е")
        qw = re.findall(r"[а-яеa-z]{4,}", (reply.get("replying_to") or "").lower().replace("ё", "е"))
        # «ок», «да», an emoji: there is no word of 4+ letters to quote, so the check cannot be met — skip it
        if re.search(r"[а-яеa-z]{4,}", last_mia) and \
                (not qw or sum(w in last_mia for w in qw) < max(1, math.ceil(0.5 * len(qw)))):
            errs.append(P.CHECK_NOT_REPLYING)
    if s is not None and v.get("mask") and v.get("mask_probe", True) and msgs and not v.get("initiative"):
        last_mia = next((h["text"] for h in reversed(s["history"]) if h["who"] == "Мия"), "")
        try:
            jm = judge_mask(last_mia, msgs)
            if jm.get("reveals_private") or jm.get("answers_directly"):
                errs.append(P.CHECK_MASK)
        except Exception as e:
            errs.append(P.CHECK_MASK_JUDGE_DOWN.format(e=e))
    joined_all = " ".join(msgs).lower()
    # the wronged party does not apologise: no «прости/извини» within a day after Mia hurt her
    if s is not None and not APOLOGIZES and s.get("hours_known", 0) - s.get("last_wrong_h", -1e9) < 24 and APOLOGY.search(joined_all):
        errs.append(P.CHECK_APOLOGY)
    if not v["disclosure"].startswith(P.DISC_DEEP) and DEEP.search(joined_all):
        errs.append(P.CHECK_DEEP.format(allowed=v["disclosure"]))
    if s is not None:
        for topic, rx in TOPICS.items():
            if retold(topic, rx, joined_all, s):
                errs.append(P.CHECK_RETOLD.format(topic=topic))
    req = v.get("request")
    if req and not req["granted"]:
        if VETO_AGREE.search(joined_all):
            errs.append(P.CHECK_AGREED)
    if v["n_msgs"] and not msgs: errs.append(P.CHECK_EMPTY)
    scene = v.get("scene")          # live scene: *actions* in asterisks are the format, paragraphs instead of messages
    if len(msgs) > (min(4, v["n_msgs"] + 2) if scene else v["n_msgs"] + 1): errs.append(P.CHECK_TOO_MANY.format(n=len(msgs)))
    for m in msgs:
        if "*" in m and not scene: errs.append(P.CHECK_STARS)
        if EMOJI.search(m) and (scene or v["mode"] in NO_EMOJI_MODES): errs.append(P.CHECK_EMOJI)
        spoken = re.sub(r"\*[^*]*\*", " ", m) if scene else m
        if v["mode"] in ("cold_short", "end_conversation") and len(spoken.split()) > 14: errs.append(P.CHECK_TOO_LONG_COLD)
    if not scene and len(EMOJI.findall(" ".join(msgs))) > 3: errs.append(P.CHECK_EMOJI_MANY)
    bad = invented_words(msgs, " ".join(h["text"] for h in (s or {}).get("history", [])))
    if v.get("hot") and len(bad) >= INVENTED_HARD: errs.append(P.CHECK_INVENTED.format(list="», «".join(bad[:4])))
    elif bad: errs.append("~" + P.CHECK_INVENTED_ONE.format(word=bad[0]))
    return errs
