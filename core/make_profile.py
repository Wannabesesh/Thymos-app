# Card -> core profile. The LLM reads the card and PROPOSES numbers; every genome value must be backed by a quote
# that literally exists in the card (code checks it). Ungrounded values fall back to 0.5 — the genome comes from the
# card, not from the generator's taste. Regexes are built by code from keywords, never written by the model.
# Usage: python make_profile.py <card.json | card.txt> [--id name]      -> profiles/<id>.json
import json, os, re, sys, math, argparse, datetime, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import proxy   # reuse upstream config/key and the voice call plumbing
import prompts as P      # every text a model reads




def card_parts(path):
    raw = open(path, encoding="utf-8").read()
    try:
        d = json.loads(raw); d = d.get("data", d)
        sample = "\n".join([d.get("first_mes", ""), d.get("mes_example", "")] + list(d.get("alternate_greetings", []) or []))
        rules = "\n".join([d.get("post_history_instructions", ""), d.get("system_prompt", ""), d.get("description", "")])
        return sample, rules
    except json.JSONDecodeError:
        return raw, raw

def card_text(path):
    raw = open(path, encoding="utf-8").read()
    try:
        d = json.loads(raw); d = d.get("data", d)
        parts = [d.get(k, "") for k in ("name", "description", "personality", "scenario", "first_mes", "mes_example", "post_history_instructions")]
        book = d.get("character_book", {}).get("entries", [])
        parts += [e.get("content", "") for e in book]
        return d.get("name", ""), "\n\n".join(p for p in parts if p)
    except json.JSONDecodeError:
        return "", raw

def norm(t): return re.sub(r"\s+", " ", re.sub(r"[«»\"'“”„]", "", t.lower())).strip()

def grounded(quote, text):
    q = norm(quote or "")
    if len(q) < 8: return False
    if q in norm(text): return True
    words = re.findall(r"\w{4,}", q)       # tolerate small edits: 80% of the content words, in one window of the card
    t = norm(text)
    return bool(words) and sum(w in t for w in words) >= math.ceil(0.8 * len(words)) and len(words) >= 3

def hour(v):
    """7, 7.5, '07:30', '7' -> 7.5"""
    s = str(v).strip()
    m = re.fullmatch(r"(\d{1,2})[:.](\d{2})", s)
    return float(m.group(1)) + float(m.group(2)) / 60 if m else float(s)

def local_utc_offset():
    return round(datetime.datetime.now().astimezone().utcoffset().total_seconds() / 3600)

def generate(path, pid=None):
    name, text = card_text(path)
    sample, rules = card_parts(path)
    msgs = [{"role": "system", "content": P.PROFILE_SYSTEM},
            {"role": "user", "content": P.PROFILE_USER.format(schema=json.dumps(P.PROFILE_SCHEMA_HINT, ensure_ascii=False, indent=1),
                                                             genes="\n".join(f"- {g}: {d}" for g, d in P.PROFILE_GENES.items()),
                                                             card=text[:24000])}]
    # one reading is noisy: read the card 3 times, take the MEDIAN of each gene, and trust a gene only if its quote
    # was verified in at least 2 of the 3 readings
    reads, usage = [], {}
    for _ in range(3):
        o, usage = proxy.call_voice(msgs, max_tokens=8000, temperature=0.2, timeout=420)   # DeepSeek reasons first: 3000 was cut off
        reads.append(o)
    out = reads[0]
    genome, evidence = {}, {}
    for g in P.PROFILE_GENES:
        vals, quotes = [], []
        for o in reads:
            e = (o.get("genes") or {}).get(g) or {}
            try: val = float(e.get("value", 0.5))
            except (TypeError, ValueError): val = 0.5
            if grounded(e.get("quote", ""), text): vals.append(val); quotes.append(e.get("quote", ""))
        ok = len(vals) >= 2
        med = sorted(vals)[len(vals) // 2] if vals else 0.5
        genome[g] = round(min(0.95, max(0.05, med)), 2) if ok else 0.5
        evidence[g] = {"values": vals, "quote": quotes[0] if quotes else "", "grounded": ok}
    ls = genome.pop("leave_speed"); evidence["self_preservation"] = evidence.pop("leave_speed")
    genome["self_preservation"] = round(min(0.9, max(0.5, 0.97 - 0.5 * ls)), 2) if evidence["self_preservation"]["grounded"] else 0.72
    evidence["self_preservation"]["note"] = "из leave_speed: порог = 0.97 − 0.5·скорость_ухода"
    fmt = (out.get("format") or "scene").lower()
    acts = len(re.findall(r"\*[^*\n]{4,}\*", sample))           # actions in *asterisks* in greeting/examples = a live scene
    no_stars = re.search(r"(без|нет)[^.\n]{0,30}звёздочк|только текст|мессенджер", rules.lower()) is not None
    messenger = (acts == 0 and fmt.startswith("mess")) or (no_stars and acts == 0)
    utc = out.get("utc_offset_h")
    shift = (int(round(float(utc))) - local_utc_offset()) if isinstance(utc, (int, float)) or (isinstance(utc, str) and re.fullmatch(r"-?\d+(\.\d+)?", utc or "")) else 0
    routine = []
    for r in out.get("routine") or []:
        try:
            a, b, act, place = hour(r[0]), hour(r[1]), str(r[2]), str(r[3])
            if b == 0: b = 24
            if 0 <= a < b <= 24: routine.append([a, b, [[act, place]]])
            elif 0 <= b < a <= 24: routine += [[a, 24.0, [[act, place]]], [0.0, b, [[act, place]]]]
        except (ValueError, IndexError, TypeError): pass
    routine.sort(key=lambda r: r[0])
    for i in range(len(routine) - 1):                         # close gaps/overlaps: each interval ends where the next starts
        routine[i][1] = routine[i + 1][0]
    if routine: routine[0][0] = 0.0; routine[-1][1] = 24.0
    routine = [r for r in routine if r[1] > r[0]]
    covered = routine and routine[0][0] == 0 and routine[-1][1] == 24 and all(routine[i][1] == routine[i + 1][0] for i in range(len(routine) - 1))
    # relationship at the start: counted only if the same answer comes with a verified quote in 2 of 3 readings
    rels = [((o.get("relation") or {}).get("value") or "").strip() for o in reads
            if grounded(((o.get("relation") or {}).get("quote") or ""), text)]
    best = max(set(rels), key=rels.count) if rels else ""
    relation = best if best in proxy.K.RELATIONS and rels.count(best) >= 2 else "strangers"
    evidence["relation"] = {"values": rels, "quote": next(((o.get("relation") or {}).get("quote", "") for o in reads
                                                          if ((o.get("relation") or {}).get("value") or "") == best), ""),
                            "grounded": relation == best and bool(best)}
    match = ([name] if name and name in text else []) + [m for m in out.get("match", []) if m and m in text and len(m) <= 40 and m != name]
    match = match[:3]
    char = out.get("char_name") or name or "Персонаж"
    pid = pid or re.sub(r"\W+", "_", (name or char).lower()).strip("_") or "auto_" + hashlib.sha1(text.encode()).hexdigest()[:8]
    prof = {
        "id": pid, "char_name": char, "match": match,
        "medium": P.MEDIUM_MESSENGER if messenger else P.MEDIUM_SCENE,
        "messenger_style": messenger, "show_actions": not messenger,
        "routine": bool(covered), "tz_shift_h": shift,
        "genome": genome, "relation": relation,
        "disclosure": {k: (out.get("disclosure") or {}).get(k, "") or d for k, d in
                       P.PROFILE_DISCLOSURE_DEFAULT.items()},
        # keyword regexes proved too noisy for auto profiles: deep disclosure is checked by a semantic judge instead
        "deep_regex": "", "topics": {}, "deep_judge": True,
        "canon": P.PROFILE_CANON.format(facts="; ".join(out.get("canon") or [])) if out.get("canon") else "",
        "generated": {"from": os.path.basename(path), "at": datetime.datetime.now().isoformat(timespec="seconds"),
                      "evidence": evidence, "utc_offset_h": utc, "deep_keywords": out.get("deep_keywords"), "routine_ok": bool(covered)},
    }
    if covered: prof["routine_table"] = routine
    return prof, usage

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("card"); ap.add_argument("--id"); ap.add_argument("--out")
    a = ap.parse_args()
    prof, usage = generate(a.card, a.id)
    out = a.out or os.path.join(HERE, "profiles", prof["id"] + ".json")
    json.dump(prof, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("saved", out)
    for g, e in prof["generated"]["evidence"].items():
        print(f"  {g:18s} {prof['genome'][g]:.2f}  {'✓' if e['grounded'] else '✗ (нет цитаты → 0.5)'}  «{(e['quote'] or '')[:70]}»")
    print("  format:", "messenger" if prof["messenger_style"] else "scene", "| tz_shift:", prof["tz_shift_h"], "| routine:", prof["routine"], "| match:", prof["match"])
