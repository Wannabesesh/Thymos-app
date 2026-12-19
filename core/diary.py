# Her diary: when the player has been away for a while, she writes a first-person entry about the evening — what she
# now thinks of the player, what she fears, what she wants, what was left unsaid. One voice-model call, at most one
# entry per her day. The entry is for Studio; its "thought" (1–2 sentences) goes to the voice on the next turns as what
# is on her mind (proxy.directive), so the next evening starts from where the last one left her.
#   chats/<chat>.diary.json = {"entries": [{day, created, upto, text, thought}]}     upto = turns the entry has read
# The diary writes story, never decisions: the core still owns her feelings, trust and what she may disclose.
import os, json, time, datetime
from shared import read_json, write_json, char_utc
import prompts as P      # every text a model reads
import life as LIFE

HERE = os.path.dirname(os.path.abspath(__file__))
CHATS = os.path.join(HERE, "chats")
IDLE_H = 2.0            # the player has been away this long: the evening is over, she writes
FRESH_DAYS = 3          # a game untouched for longer is not written about (old games stay as they are)
NEW_TURNS = 4           # at least this many turns since the last entry
CARRY_TURNS = 8         # the entry's thought stays with her for this many turns after it
TALK_TURNS = 16         # how much of the conversation the writer reads
RETRY_MIN = 30
KEEP_ENTRIES = 60
_failed = {}            # chat -> time of the last failed entry

def path(cid): return os.path.join(CHATS, cid + ".diary.json")

def load(cid): return read_json(path(cid), {}) or {}

def entries(cid): return load(cid).get("entries", [])

def save(cid, D): write_json(path(cid), D, indent=1)

def last_thought(cid, n_turns):
    """What is on her mind from the last entry, for the voice; '' when there is none or it is old news."""
    es = entries(cid)
    if not es: return ""
    e = es[-1]
    return e.get("thought", "") if 0 <= n_turns - e.get("upto", 0) <= CARRY_TURNS else ""

def her_day(p, ts=None):
    """Her life-day (05:00 to 05:00 in her time zone) of a moment."""
    utc = datetime.datetime.fromtimestamp(ts or time.time(), datetime.timezone.utc)
    return LIFE.life_date(LIFE.her_now(char_utc(p), utc)).isoformat()

def due(cid, c, p, now=None):
    """Is it time for an entry: the player away for IDLE_H (but not for days), enough new turns, none yet today."""
    now = now or time.time()
    lt, n = c.get("last_time"), len(c.get("processed") or [])
    if not lt or now - lt < IDLE_H * 3600 or now - lt > FRESH_DAYS * 86400 or n < NEW_TURNS: return False
    t = _failed.get(cid)
    if t and now - t < RETRY_MIN * 60: return False
    es = entries(cid)
    if not es: return True
    last = es[-1]
    return n - last.get("upto", 0) >= NEW_TURNS and last.get("day") != her_day(p, lt)

def log_rows(cid):
    """The journal of the chat, swipes folded: the last reply to each player message (in order)."""
    out = []
    try:
        for line in open(os.path.join(CHATS, cid + ".log.jsonl"), encoding="utf-8"):
            try: r = json.loads(line)
            except ValueError: continue
            if out and out[-1].get("user_msg") == r.get("user_msg"): out[-1] = r
            else: out.append(r)
    except OSError: pass
    return out

def _clip(t, n):
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"

def feel_words(s, user):
    """The core's state in words, for the writer's tone (it must not contradict the core)."""
    if not s: return P.DIARY_FEEL_EVEN
    trust = s.get("trust_pos", 0) - 0.5 * s.get("trust_neg", 0)
    w = []
    if s.get("warmth", 0) > 0.5: w.append(P.DIARY_FEEL_WARM.format(user=user))
    w.append(P.DIARY_TRUST_HIGH if trust > 0.6 else (P.DIARY_TRUST_LOW if trust < 0.25 else P.DIARY_TRUST_MID))
    if s.get("irritation", 0) > 0.4: w.append(P.DIARY_FEEL_IRRITATED)
    if s.get("anxiety", 0) > 0.45: w.append(P.DIARY_FEEL_ANXIOUS)
    if s.get("trust_neg", 0) > 0.3: w.append(P.DIARY_FEEL_HURT)
    if s.get("ended"): w.append(P.DIARY_FEEL_ENDED)
    return "; ".join(w)

def build_task(cid, c, p, user, card, facts, summary):
    char = p.get("char_name", "")
    es = entries(cid)
    since = es[-1]["created"] if es else ""
    rows = [r for r in log_rows(cid) if r.get("t", "") > since][-TALK_TURNS:]
    talk = "\n".join(f"{user}: {_clip(r.get('user_msg'), 400)}\n{char}: {_clip(r.get('reply'), 500)}" for r in rows)
    lt = c.get("last_time") or time.time()
    her = LIFE.her_now(char_utc(p))
    parts = [P.DIARY_TASK_HEAD.format(char=char, user=user, now=her.strftime("%H:%M"),
                                      ago=max(1, round((time.time() - lt) / 3600)))]
    if card.strip(): parts.append(P.DIARY_TASK_CARD.format(card=_clip(card.replace("{{user}}", user).replace("{{char}}", char), 2500)))
    if p.get("canon"): parts.append(P.DIARY_TASK_CANON.format(canon=p["canon"].replace("{{user}}", user)))
    parts.append(P.DIARY_TASK_FEEL.format(feel=feel_words(c.get("state"), user)))
    if summary: parts.append(P.DIARY_TASK_SUMMARY.format(summary=_clip(summary, 1500)))
    if facts: parts.append(P.DIARY_TASK_FACTS.format(facts="\n".join("- " + f for f in facts)))
    if es: parts.append(P.DIARY_TASK_PREV.format(prev="\n\n".join(f"[{e['day']}] {e['text']}" for e in es[-2:])))
    parts.append(P.DIARY_TASK_TALK.format(talk=talk or P.DIARY_TALK_NONE))
    return "\n\n".join(parts)

def write(cid, c, p, user, card, facts, summary, call, log=print):
    """One entry (a voice-model call). Returns the entry or None."""
    char = p.get("char_name", "")
    try:
        out, _ = call([{"role": "system", "content": P.DIARY_SYSTEM.format(char=char, user=user)},
                       {"role": "user", "content": build_task(cid, c, p, user, card, facts, summary)}],
                      max_tokens=2000, temperature=0.9, timeout=150)
        text = str(out.get("entry") or "").strip()
        if len(text) < 40: raise ValueError("пустая запись")
    except Exception as e:
        _failed[cid] = time.time()
        log(f"[diary] {cid}: no entry ({e})")
        return None
    e = dict(day=her_day(p, c.get("last_time")), created=datetime.datetime.now().isoformat(timespec="seconds"),
             upto=len(c.get("processed") or []), text=_clip(text, 2500), thought=_clip(out.get("thought"), 300))
    D = load(cid); D["entries"] = (D.get("entries", []) + [e])[-KEEP_ENTRIES:]
    save(cid, D); _failed.pop(cid, None)
    log(f"[diary] {cid}: entry for {e['day']} ({len(e['text'])} chars) | {e['thought']}")
    return e

def delete(cid, created):
    D = load(cid)
    D["entries"] = [e for e in D.get("entries", []) if e.get("created") != created]
    save(cid, D)
