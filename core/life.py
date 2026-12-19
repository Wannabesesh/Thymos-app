# Her own life between your messages: a day plan written ONCE per her day by an LLM, read by code every turn.
#   chats/<chat>.life.json = {"week": {text, since}, "day": {date, goal, schedule[], events[]}, "prev": <yesterday's day>}
#   schedule slot: {from, to, activity, place, busy 0/1/2, aim}   hours in "life-day" time: 05:00 = 5 ... 04:59 next night = 28.98
#   event:         {id, at, what, mood -1..1}
# The generator writes story, never decisions: nothing about the player, her deep layer or the relationship (the core owns those).
# See claude-project/docs/LIFE.md.
import os, re, math, datetime, threading
from shared import read_json, write_json
import prompts as P      # every text a model reads

HERE = os.path.dirname(os.path.abspath(__file__))
CHATS = os.path.join(HERE, "chats")
DAY_START = 5.0                 # her day begins at 05:00: a message at 01:00 still belongs to her evening
WEEK_DAYS = 7
RETRY_MIN = 20                  # after a failed generation, wait this long before trying again
MOOD_HL_H = 6.0                 # an event's mood fades with this half-life
WEEKDAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
_failed = {}                    # chat -> time of the last failed generation (in memory: a restart may try again)

# ---------------------------------------------------------------- time
def her_now(tz, utc_now=None):
    """Her wall clock (naive datetime) for a UTC offset in hours."""
    utc_now = utc_now or datetime.datetime.now(datetime.timezone.utc)
    return (utc_now + datetime.timedelta(hours=float(tz))).replace(tzinfo=None)

def life_date(now):
    return (now - datetime.timedelta(hours=DAY_START)).date()

def life_hour(now):
    """Hours since the start of her life-day's calendar date: 05:00 -> 5.0, 01:00 next night -> 25.0."""
    h = now.hour + now.minute / 60.0
    return h + 24 if h < DAY_START else h

def parse_h(v):
    """'08:30' / '8:30' / 8.5 -> 8.5 in life-day time (times before 05:00 are the coming night: +24)."""
    if isinstance(v, (int, float)): h = float(v)
    else:
        m = re.match(r"\s*(\d{1,2})(?:[:.](\d{2}))?", str(v or ""))
        if not m: return None
        h = int(m.group(1)) + int(m.group(2) or 0) / 60.0
    if h < 0 or h > 30: return None
    return h + 24 if h < DAY_START else h

def fmt_h(h):
    h = h % 24
    return f"{int(h):02d}:{int(round((h % 1) * 60)) % 60:02d}"

# ---------------------------------------------------------------- storage
def path(cid): return os.path.join(CHATS, cid + ".life.json")

def load(cid): return read_json(path(cid), {})

def save(cid, L): write_json(path(cid), L, indent=1)

# ---------------------------------------------------------------- generation

def _clip(t, n): t = str(t or "").strip(); return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"

def _part(t, n):
    """A phrase that goes inside a sentence («она {activity}», «хочет успеть: {aim}»): lower-case start, no final dot."""
    t = _clip(t, n).rstrip(" .;")
    return t[:1].lower() + t[1:] if t[:2] != t[:2].upper() else t      # keep acronyms («ТЗ», «IKEA»)

def _routine_hint(p):
    rt = p.get("routine_table") or []
    return "; ".join(f"{fmt_h(a)}–{fmt_h(b)} " + "/".join(x[0] for x in opts) for a, b, opts in rt)

def build_task(p, ctx, date, week, prev):
    wd, user = WEEKDAYS[date.weekday()], ctx.get("user") or P.DAY_USER_FALLBACK
    parts = [P.DAY_TASK_HEAD.format(char=p.get("char_name", P.DAY_CHAR_FALLBACK), weekday=wd, date=date.isoformat(), user=user)]
    if p.get("canon"): parts.append(p["canon"].replace("{{user}}", user))
    card = (ctx.get("card") or "").replace((p.get("preset") or "").strip() or "\0", "")   # the game rules are not her life
    if card.strip(): parts.append(P.DAY_TASK_CARD.format(card=_clip(card.replace("{{user}}", user), 2500)))
    routine = _routine_hint(p)
    if routine: parts.append(P.DAY_TASK_ROUTINE.format(routine=routine))
    light = (p.get("disclosure") or {}).get("light")
    if light: parts.append(P.DAY_TASK_LIGHT.format(light=light))
    if ctx.get("summary"): parts.append(P.DAY_TASK_SUMMARY.format(summary=_clip(ctx["summary"], 1500)))
    if ctx.get("her_recent"): parts.append(P.DAY_TASK_RECENT.format(recent="\n".join("- " + _clip(t, 220) for t in ctx["her_recent"])))
    if prev:
        ev = "; ".join(e["what"] for e in prev.get("events", []))
        parts.append(P.DAY_TASK_YESTERDAY.format(goal=prev.get("goal", ""), events=ev or "—"))
    if week: parts.append(P.DAY_TASK_WEEK.format(week=week["text"]))
    else: parts.append(P.DAY_TASK_NO_WEEK)
    return "\n\n".join(parts)

def parse_day(out, date):
    """Validate the generator's JSON into a day; raises ValueError if nothing usable."""
    sched = []
    for x in out.get("schedule") or []:
        if not isinstance(x, dict): continue
        a, b = parse_h(x.get("from")), parse_h(x.get("to"))
        if a is None or b is None: continue
        if b <= a: b = a + 0.5
        sched.append(dict(**{"from": round(a, 2), "to": round(min(b, DAY_START + 24), 2)},
                          activity=_part(x.get("activity"), 80), place=_part(x.get("place"), 40),
                          busy=max(0, min(2, int(x.get("busy") or 0))) if str(x.get("busy", 0)).isdigit() else 0,
                          aim=_part(x.get("aim"), 100)))
    sched = [x for x in sorted(sched, key=lambda x: x["from"]) if x["activity"]]
    if len(sched) < 3: raise ValueError("расписание пустое")
    for i in range(len(sched) - 1):                       # overlaps: the earlier slot ends where the next begins
        sched[i]["to"] = min(sched[i]["to"], sched[i + 1]["from"]) if sched[i + 1]["from"] > sched[i]["from"] else sched[i]["to"]
    wake, bed = sched[0]["from"], sched[-1]["to"]
    events = []
    for x in out.get("events") or []:
        if not isinstance(x, dict): continue
        at = parse_h(x.get("at"))
        if at is None or not str(x.get("what") or "").strip(): continue
        try: mood = max(-1.0, min(1.0, float(x.get("mood") or 0)))
        except (TypeError, ValueError): mood = 0.0
        events.append(dict(at=round(min(max(at, wake), bed), 2), what=_clip(x["what"], 240), mood=round(mood, 2)))
    events = sorted(events, key=lambda e: e["at"])[:3]
    for i, e in enumerate(events): e["id"] = f"{date.isoformat()}#{i + 1}"
    return dict(date=date.isoformat(), goal=_part(out.get("day_goal"), 160), schedule=sched, events=events,
                generated=datetime.datetime.now().isoformat(timespec="seconds"))

_making = set()                 # chats whose day is being written in the background

def ensure_day(cid, p, ctx, call, log=print, utc_now=None, background=False):
    """The life file with today's day in it, generating the day if needed. Returns {} if there is no day and none could be made.
    background=True: the turn does not wait for the plan (an 8000-token call): it is written in a thread, and until then
    there is no plan for today (the usual routine holds for that turn or two)."""
    now = her_now(ctx["tz"], utc_now); date = life_date(now)
    L = load(cid)
    if (L.get("day") or {}).get("date") == date.isoformat(): return L
    t = _failed.get(cid)
    if t and (datetime.datetime.now() - t).total_seconds() < RETRY_MIN * 60: return L if L.get("day") else {}
    if background:
        if cid not in _making:
            _making.add(cid)
            def run():
                try: ensure_day(cid, p, ctx, call, log, utc_now)
                finally: _making.discard(cid)
            threading.Thread(target=run, daemon=True).start()
        return L if L.get("day") else {}
    week = L.get("week")
    if week:
        try:
            if (date - datetime.date.fromisoformat(week["since"])).days >= WEEK_DAYS: week = None
        except Exception: week = None
    old = L.get("day")
    prev = old if old and old.get("date") == (date - datetime.timedelta(days=1)).isoformat() else None
    try:
        out, _ = call([{"role": "system", "content": P.DAY_SYSTEM}, {"role": "user", "content": build_task(p, ctx, date, week, prev)}],
                      max_tokens=8000, temperature=0.9, timeout=150)
        day = parse_day(out, date)
    except Exception as e:
        _failed[cid] = datetime.datetime.now()
        log(f"[life] {cid}: day not generated ({e}); the usual routine stays")
        return L if L.get("day") else {}
    if not week:
        wg = _part(out.get("week_goal"), 160)
        week = {"text": wg, "since": date.isoformat()} if wg else None
    L = {"week": week, "day": day, "prev": prev}
    save(cid, L); _failed.pop(cid, None)
    log(f"[life] {cid}: day {day['date']} — {day['goal']} | {len(day['schedule'])} slots, {len(day['events'])} events")
    return L

# ---------------------------------------------------------------- reading it each turn
def view(L, tz, utc_now=None):
    """What is true for her right now: slot, events that already happened, the day's mood. None if no day for today."""
    day = (L or {}).get("day")
    now = her_now(tz, utc_now)
    if not day or day.get("date") != life_date(now).isoformat(): return None
    h = life_hour(now)
    slot = next((x for x in day["schedule"] if x["from"] <= h < x["to"]), None)
    if slot is None:
        asleep = h < day["schedule"][0]["from"] or h >= day["schedule"][-1]["to"]
        slot = dict(activity="спит" if asleep else P.LIFE_GAP_ACTIVITY, place=P.LIFE_GAP_PLACE, busy=2 if asleep else 0, aim="")
    happened = [e for e in day["events"] if e["at"] <= h]
    done = [x for x in day["schedule"] if x["to"] <= h][-3:]
    mood = sum(e["mood"] * math.pow(0.5, (h - e["at"]) / MOOD_HL_H) for e in happened)
    return dict(time=fmt_h(h), hour=h % 24, lhour=round(h, 2), weekday=WEEKDAYS[now.weekday()], activity=slot["activity"], place=slot["place"],
                busy=slot.get("busy", 0), aim=slot.get("aim", ""), asleep=slot["activity"] == "спит",
                goal=day.get("goal", ""), week=((L.get("week") or {}).get("text") or ""), happened=happened, done=done,
                mood=round(max(-1.0, min(1.0, mood)), 3))

def awake(vw):
    """She was asleep by her plan, but you have been texting minutes ago: she has not fallen asleep yet."""
    if not vw or not vw["asleep"]: return vw
    return dict(vw, activity=P.LIFE_AWAKE_ACTIVITY, place=P.LIFE_AWAKE_PLACE, busy=0, asleep=False)

QUIET_MODES = ("cold_short", "guarded", "sarcasm_rebuff", "silent", "end_conversation")

def offer(vw, told, mode):
    """The event she may share on this turn: happened, not told yet, the newest; none in a closed mood.
    They are small talk about her day, not personal disclosure, so the disclosure gate does not hold them back."""
    if not vw or mode in QUIET_MODES: return []
    return [e for e in reversed(vw["happened"]) if e["id"] not in told][:1]

def lines(vw, told, offered):
    """Directive lines for the voice (the 'now' line itself comes from the scene, see proxy.directive)."""
    if not vw: return []
    out = []
    if vw["done"]: out.append(P.LIFE_DONE.format(done="; ".join(
        f"{fmt_h(x['from'])}–{fmt_h(x['to'])} {x['activity']}" for x in vw["done"])))
    goals = [g for g in (P.LIFE_GOAL_TODAY.format(goal=vw["goal"]) if vw["goal"] else "",
                         P.LIFE_GOAL_WEEK.format(week=vw["week"]) if vw["week"] else "") if g]
    if goals: out.append(P.LIFE_GOALS.format(goals="; ".join(goals)))
    if offered:
        def tone(m): return P.LIFE_UPSET if m <= -0.3 else (P.LIFE_PLEASED if m >= 0.3 else "")
        out.append(P.LIFE_OFFER.format(events="; ".join(f"[{e['id']}] {fmt_h(e['at'])} {e['what']}{tone(e['mood'])}" for e in offered)))
    done = [e["what"] for e in vw["happened"] if e["id"] in told]
    if done: out.append(P.LIFE_TOLD.format(told="; ".join(done)))
    return out

def keep_told(told, today):
    """Told ids of today and yesterday only (the list lives in the chat state and would grow forever)."""
    y = (datetime.date.fromisoformat(today) - datetime.timedelta(days=1)).isoformat()
    return [t for t in told if t.split("#")[0] in (today, y)]
