# «She writes first» (texting games only): the rules that decide whether she texts the player now.
# Pure functions; the proxy runs them on a Studio poll (every few minutes) and, when one fires, the voice writes the
# message under the core's verdict, checked like any reply. Values from the design (docs/superpowers/specs/2026-12-16-*).
import engine as K

LIMIT = {"rare": 1, "sometimes": 2, "often": 3}            # her first messages per day (the player's day)
MIN_SILENCE_H = {"rare": 8, "sometimes": 4, "often": 2}    # no first message sooner after the last word of either side
BASE = {"rare": 0.01, "sometimes": 0.02, "often": 0.04}    # chance per poll (every 5 min), scaled by loneliness and warmth
NUDGE_AFTER_H = 3          # an anxious one asks «ты тут?» once, this long after her unanswered message
ANXIOUS = 0.6              # genome.vulnerability from which she nudges
PROUD = 0.5                # genome.grudge from which she waits for the player after a fight
FIGHT_IRRITATION, FIGHT_TRUST_NEG = 0.5, 0.4


def quiet(hour, q):
    """Is `hour` (player's local, 0..24) inside the quiet range [from, to)? The range may wrap midnight; from == to = off."""
    a, b = q
    if a == b: return False
    return a <= hour < b if a < b else (hour >= a or hour < b)


def due(p, feel, init, vw, rules, now, rng):
    """(kind, why): kind None / "first" / "nudge". feel: her feelings (chat state); init: this chat's initiative record
    {day, count, last, nudged}; vw: her day now (life.view) or None; rules: {freq, quiet, hour, day, last_player, last_any}."""
    if not p.get("messenger_style"): return None, "сцена: первой не пишет"
    if quiet(rules["hour"], rules.get("quiet", [23, 9])): return None, "тихие часы"
    if vw and vw.get("asleep"): return None, "она спит"
    freq = rules.get("freq") if rules.get("freq") in LIMIT else "sometimes"
    count = init.get("count", 0) if init.get("day") == rules["day"] else 0
    if count >= LIMIT[freq]: return None, "лимит на сегодня"
    g = p.get("genome") or {}
    # her own message still unanswered: the app says when it is (last_init: her latest first-message still in the chat,
    # 0 if he answered or it was deleted/swiped away); without it, the core's own record
    last_her = rules["last_init"] if "last_init" in rules else init.get("last", 0)
    if last_her > rules.get("last_player", 0):
        if init.get("nudged"): return None, "уже напоминала"
        if g.get("vulnerability", 0.5) >= ANXIOUS and now - last_her >= NUDGE_AFTER_H * 3600:
            return "nudge", "он не ответил на её сообщение, и ей неспокойно"
        return None, "ждёт ответа"
    fight = feel.get("irritation", 0) >= FIGHT_IRRITATION or feel.get("trust_neg", 0) >= FIGHT_TRUST_NEG
    if fight and g.get("grudge", 0.5) >= PROUD: return None, "обижена: ждёт, что он напишет сам"
    if now - rules.get("last_any", 0) < MIN_SILENCE_H[freq] * 3600: return None, "недавно говорили"
    chance = BASE[freq] * (0.5 + g.get("loneliness", 0.5)) * (0.5 + feel.get("warmth", 0.2))
    if rng.random() >= chance: return None, "не сейчас"
    if fight: return "first", "после ссоры ей хочется помириться"
    if vw and vw.get("activity"): return "first", f"у неё сейчас: {vw['activity']}"
    return "first", "давно не говорили, она соскучилась"


def record(init, kind, rules, now):
    """The chat's initiative record after she wrote (kind "first" or "nudge")."""
    count = init.get("count", 0) if init.get("day") == rules["day"] else 0
    return {"day": rules["day"], "count": count + 1, "last": now, "nudged": kind == "nudge"}


def neutral_x():
    """A sensor reading of «nothing happened»: the core's verdict for a message she starts herself."""
    x = {}
    for k, sch in K.X_SCHEMA["properties"].items():
        t = sch.get("type")
        x[k] = 0.0 if t == "number" else False if t == "boolean" else [] if t == "array" else ""
    x.update(action_type="small_talk", request_type="none", insult_target="никто")
    return x
