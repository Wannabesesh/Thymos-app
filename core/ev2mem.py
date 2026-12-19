"""ev2 — долгая память персонажа по модели автора (проверена на стенде, 2026-12-16:
61.5% побед против простой памяти, p=0.012; ложные воспоминания принимает 2/24 против 6/24).

- Дерево «центр → группы → листья» (знания и эпизоды), от общего к частному. Строится по карточке один раз на профиль.
- Память — инструмент: планировщик решает, спрашивают ли о прошлом и что именно; иначе память молчит
  (спонтанные воспоминания в этой сборке выключены).
- Поиск по смыслу (локальные эмбеддинги multilingual-e5-large), несколько кандидатов, одна проверка узнавания:
  yes / contra (помнит иначе — поправит) / partial / no.
- Забывание и чёткость обрывков — активация ACT-R (Павлик), порог τ, шум.
- «Не помню» ≠ «не было»: чужое утверждение о забытом — сомнение, а не согласие.
- Хранитель раз в 5 ходов дописывает в дерево то, что было в игре.
Свайп/правка: память каждого хода хранится снимком ev2/<чат>/t<N>.json, ход пересчитывается от прошлого снимка."""
import json, math, os, hashlib, re, threading, glob, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "ev2"); os.makedirs(DIR, exist_ok=True)
MODELS = os.path.join(HERE, "ev2_models")

PA, PC = 0.177, 0.217      # Pavlik & Anderson: адаптивный распад
H = 0.025                  # сжатие времени вне сцены
TAU = -1.0                 # порог вспоминания
NOISE = 0.3
TOT = 0.5                  # «вертится на языке»
CLAR_S = 0.5
DK = {"gist": 1.0, "detail": 0.0, "verbatim": -0.7}
FAB = {"neg": 1 / 200, "pos": 1 / 400}
Z_MIN = 2.0                # ниже — в памяти ничего про это нет
Z0, WS = 2.0, 0.6
DESCEND = 0.15
TRAITS = {"yield": 0.3, "shift": 0.35, "msc": 0.6}
PARTNER = "o_user"
FULL, VEIL = "\x01", "\x02"   # строки тайны: показать при глубоком раскрытии / вместо него

_model, _mlock = None, threading.Lock()
def model():
    global _model
    with _mlock:
        if _model is None:
            from fastembed import TextEmbedding
            _model = TextEmbedding("intfloat/multilingual-e5-large", cache_dir=MODELS)
    return _model

_EMB = {}; _elock = threading.Lock()
EMB_FP = os.path.join(DIR, "emb_cache.json")
def embed(texts):
    with _elock:
        if not _EMB and os.path.exists(EMB_FP): _EMB.update(json.load(open(EMB_FP, encoding="utf-8")))
        keys = [hashlib.md5(t.encode()).hexdigest() for t in texts]
        miss = [t for t, k in zip(texts, keys) if k not in _EMB]
        if miss:
            for t, v in zip(miss, model().embed(miss)):
                v = np.asarray(v); _EMB[hashlib.md5(t.encode()).hexdigest()] = (v / np.linalg.norm(v)).round(5).tolist()
            save_json(EMB_FP, _EMB)
        return np.array([_EMB[k] for k in keys])

def save_json(fp, obj, indent=None):
    """Write whole or not at all: a crash or exit mid-write must not leave an empty snapshot."""
    tmp = fp + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(obj, f, ensure_ascii=False, indent=indent)
    os.replace(tmp, fp)

def load_snap(fp, user):
    try: return Store(json.load(open(fp, encoding="utf-8")), user)
    except (ValueError, OSError): return None

def sig(x): return 1 / (1 + math.exp(-max(-30, min(30, x))))


class Store:
    def __init__(self, d, user="собеседник"):
        self.nodes = d.get("nodes", {}); self.props = d.get("props", {}); self.sources = d.get("sources", {})
        self.pclock = d.get("pclock", 10000.0); self.last_sim = d.get("last_sim"); self.objects = d.get("objects", {})
        self.last_bias = d.get("last_bias", [0, 0]); self.log = d.get("log", [])[-50:]; self.user = user

    def dump(self):
        return {k: getattr(self, k) for k in ("nodes", "props", "sources", "pclock", "last_sim", "objects", "last_bias", "log")}

    # ---------------------------------------------------------------- время и сила
    def tick(self, sim_now):
        if self.last_sim is not None and sim_now > self.last_sim:
            dt_h = (sim_now - self.last_sim) / 60
            self.pclock += dt_h if dt_h <= 1 else 1 + (dt_h - 1) * H
        self.last_sim = sim_now

    def base(self, n, at=None):
        at = self.pclock if at is None else at
        s = sum(max(0.05, at - t) ** -d for t, d in n["pres"] if t < at)
        return math.log(s) if s > 0 else -9

    def present(self, n, t=None):
        t = self.pclock if t is None else t
        n["pres"].append([t, round(PC * math.exp(min(3, self.base(n, t))) + PA, 4)])

    # ---------------------------------------------------------------- дерево
    def kids(self, nid): return [k for k, n in self.nodes.items() if n.get("parent") == nid]
    def path(self, nid):
        out, cur, seen = [], self.nodes.get(nid), set()
        while cur and id(cur) not in seen:
            seen.add(id(cur)); out.append(cur["title"]); cur = self.nodes.get(cur.get("parent"))
        return list(reversed(out))
    def text(self, nid):
        n = self.nodes[nid]
        return "passage: " + " › ".join(self.path(nid)) + ". " + n.get("gist", "") + " " + "; ".join(f["text"] for f in n.get("fragments", []))

    def zscores(self, query):
        ids = list(self.nodes)
        D = embed([self.text(i) for i in ids]); q = embed(["query: " + query])[0]
        s = D @ q
        z = (s - s.mean()) / (s.std() + 1e-9)
        return dict(zip(ids, z.tolist()))

    def descend(self, z):
        sub = {}
        def best(nid):
            if nid not in sub: sub[nid] = max([z[nid]] + [best(k) for k in self.kids(nid)])
            return sub[nid]
        roots = [k for k, n in self.nodes.items() if not n.get("parent")]
        cur = max(roots, key=best); trail = [cur]
        while True:
            ks = self.kids(cur)
            if not ks: break
            k = max(ks, key=best)
            if best(k) < z[cur] + DESCEND: break
            cur = k; trail.append(cur)
        return cur, trail

    def activation(self, nid, z, rnd):
        u = min(0.999, max(0.001, rnd.random()))
        det = self.base(self.nodes[nid]) + WS * (z - Z0)
        return det, det + NOISE * math.log(u / (1 - u))

    def clarity(self, n, A, f):
        aro = (n.get("affect") or {}).get("arousal", 0.3)
        Af = A + DK.get(f.get("kind"), 0) + (0.7 if f.get("central") else -0.3 * aro) + 1.5 * (f.get("enc", 0.5) - 0.5) - (1.0 if f.get("variant_of") is not None else 0)
        return sig((Af - TAU) / CLAR_S)

    def feeling_node(self, nid):
        cur = self.nodes.get(nid)
        while cur:
            if (cur.get("affect") or {}).get("valence") is not None and cur.get("kind") != "center": return cur
            cur = self.nodes.get(cur.get("parent"))
        return None

    def valence(self, n):
        a = n.get("affect") or {}; v = a.get("valence", 0) or 0
        if a.get("felt_at") is None: return v
        return v * math.exp(-(FAB["neg"] if v < 0 else FAB["pos"]) * (self.pclock - a["felt_at"]))

    def obj(self, o): return self.user if o == PARTNER else self.objects.get(o, o)

    def render(self, r):
        n = self.nodes[r["node"]]; A = r["det"]
        def lab(c): return "чётко" if c >= 0.75 else "смутно" if c >= 0.45 else "еле-еле"
        gc = self.clarity(n, A, {"kind": "gist", "central": True, "enc": 0.6})
        out = [f"Вспоминаешь: [{' › '.join(self.path(r['node']))}] — {n.get('gist', '')}" + ("" if gc >= 0.75 else f" ({lab(gc)})")]
        frs = [(f, self.clarity(n, A, f)) for f in n.get("fragments", [])]
        fr = [f"{'«' + f['text'] + '»' if f.get('kind') == 'verbatim' else f['text']} ({lab(c)})" for f, c in sorted(frs, key=lambda x: -x[1]) if c > 0.2]
        if fr: out.append("  обрывки: " + "; ".join(fr[:5]))
        if any(c <= 0.2 for _, c in frs): out.append("  остальные подробности стёрлись")
        fn = self.feeling_node(r["node"])
        if fn:
            a = fn.get("affect") or {}; v = self.valence(fn)
            feel = ", ".join(f"{e} ({self.obj(o)})" for o, e in (a.get("feel") or {}).items() if e)
            if feel:
                inten = abs(v) * (0.5 + a.get("arousal", 0.3))
                out.append(f"  чувство к этому: {feel} — {'сильное' if inten > 0.8 else 'ощутимое' if inten > 0.4 else 'слабое, притупилось'}")
        if n.get("source") not in (None, "self", "observed"):
            out.append(f"  знаешь это со слов: {self.obj(n['source'])}")
        if not self.is_deep(r["node"]): return out
        a = (fn or {}).get("affect") or {}
        emo = sorted({e for e in (a.get("feel") or {}).values() if e})
        veil = ("Вспоминаешь: задето что-то из самого тайного" + (f" — {', '.join(emo)}" if emo else "") +
                ". Ты знаешь, в чём дело, и помнишь это. Вслух не рассказывай: откажись, отрежь, переведи разговор — "
                "но не говори, что не знаешь или не помнишь.")
        return [FULL + l for l in out] + [VEIL + veil]

    def is_deep(self, nid): return (self.nodes.get(nid) or {}).get("layer") == "deep"

    def beliefs(self, query):
        if not self.props: return []
        ids = list(self.props)
        Pm = embed(["passage: " + self.props[i]["text"] for i in ids]); q = embed(["query: " + query])[0]
        s = Pm @ q; out = []
        for i, sv in zip(ids, s):
            p = self.props[i]
            if sv < 0.84 or p.get("valid_to"): continue
            c = p["credence"]
            w = "в этом нет сомнений" if c > 0.85 else "скорее веришь" if c > 0.6 else "не знаешь, верить ли" if c > 0.4 else "скорее не веришь" if c > 0.15 else "не веришь"
            src = "" if p.get("source") in (None, "self") else f", со слов: {self.obj(p['source'])}"
            out.append(f"  ты считаешь: «{p['text']}» — {w}{src}")
        return out[:2]

    def trust_word(self):
        t = self.sources.get(PARTNER, 0.5)
        return "полное" if t > 0.9 else "большое" if t > 0.7 else "среднее, с оглядкой" if t > 0.4 else "слабое"

    def node_brief(self, nid):
        n = self.nodes[nid]
        return " › ".join(self.path(nid)) + ": " + n.get("gist", "") + " | " + "; ".join(f["text"] for f in n.get("fragments", []))

    def candidates(self, z, k=4):
        nid, trail = self.descend(z)
        out = [nid]
        par = self.nodes[nid].get("parent")
        pool, stack = [], list(self.kids(nid)) + [x for x in (self.kids(par) if par else []) if x != nid]
        while stack:
            x = stack.pop(); pool.append(x); stack += [c for c in self.kids(x) if c != nid and c not in pool]
        if pool: out.append(max(pool, key=lambda x: z[x]))
        for x in sorted(z, key=lambda x: -z[x]):
            if len(out) >= k: break
            if x not in out and self.nodes[x].get("kind") != "center": out.append(x)
        return [x for x in dict.fromkeys(out) if z[x] >= Z_MIN], trail

    def turn(self, plan, sim_now, turn, rnd, verify=None):
        """Порождение → узнавание: на каждый запрос несколько кандидатов, verify одним вызовом выбирает правду."""
        self.tick(sim_now)
        lines, res = [], []
        u = self.user
        qs = [dict(q, kind="query") for q in (plan.get("queries") or [])[:3] if str(q.get("q", "")).strip()]
        cs = [dict(c, kind="claim") for c in (plan.get("claims") or [])[:2] if str(c.get("text", "")).strip()]
        work = []
        for it in qs + cs:
            q = it.get("q") or it.get("text"); z = self.zscores(q)
            cand, trail = self.candidates(z)
            work.append((it, q, z, cand, trail))
        pairs = [(i, c) for i, (it, q, z, cand, trail) in enumerate(work) for c in cand]
        if verify and pairs:
            vs = verify([((work[i][0]["text"] if work[i][0]["kind"] == "claim" else work[i][1]), self.node_brief(c), work[i][0]["kind"] == "claim")
                         for i, c in pairs])
        else: vs = ["partial"] * len(pairs)
        RANK = {"yes": 3, "contra": 3, "partial": 1, "no": 0}
        for i, (it, q, z, cand, trail) in enumerate(work):
            why = "claim" if it["kind"] == "claim" else "asked"
            got = [(c, v) for (j, c), v in zip(pairs, vs) if j == i]
            r = {"q": q, "why": why, "trail": trail, "cands": [f"{c}:{v}" for c, v in got]}
            if it["kind"] == "claim": r["claim"] = it["text"]
            best = max(got, key=lambda cv: (RANK.get(cv[1], 0), z[cv[0]]), default=None)
            if not best or RANK.get(best[1], 0) == 0:
                k0 = cand[0] if cand else trail[-1]
                r.update(status="absent", node=k0, z=round(z[k0], 2), verdict=(best or [0, "no"])[1])
            else:
                c, v = best
                det, A = self.activation(c, z[c] - (0 if c == cand[0] else 0.3), rnd)
                st = "recall" if A > TAU else "tot" if A > TAU - TOT else "forgot"
                if st == "recall": self.present(self.nodes[c])
                r.update(status=st, node=c, z=round(z[c], 2), A=round(A, 2), det=det, verdict=v)
            res.append(r)
        seen = set()
        for r in res:
            if r["why"] == "claim": continue
            q = r["q"]
            if r["status"] == "recall":
                if r["node"] in seen: continue
                seen.add(r["node"])
                lines += self.render(r) + [FULL + b if self.is_deep(r["node"]) else b for b in self.beliefs(q)]
                if r.get("verdict") == "partial": lines.append(f"  (это рядом, но прямо про «{q}» тут ничего нет)")
            elif r["status"] == "tot": lines.append(f"Про «{q}» вертится что-то, но толком не вспомнить.")
            else: lines.append(f"Про «{q}» ты ничего не помнишь." + (" (Не помнить — не значит, что этого не было.)" if r["status"] == "forgot" else ""))
        for r in res:
            if r["why"] != "claim": continue
            ct = r["claim"]
            bl = [FULL + b if self.is_deep(r["node"]) else b for b in self.beliefs(ct)] if r["status"] == "recall" else []
            if r["status"] == "recall" and r.get("verdict") == "contra":
                lines += [f"{u} утверждает: «{ct}» — а ты помнишь иначе:"] + self.render(r) + bl + \
                         ["  Твоя память тут расходится с этими словами — поправь по тому, что помнишь (своими словами, без «может, и так»)."]
            elif r["status"] == "recall" and r.get("verdict") == "yes":
                lines += [f"{u} утверждает: «{ct}» — это сходится с тем, что ты помнишь:"] + self.render(r) + bl
            elif r["status"] == "recall":
                lines += [f"{u} утверждает: «{ct}». Сверь со своей памятью:"] + self.render(r) + bl
            else:
                lines.append(f"{u} утверждает: «{ct}» — а ты этого не помнишь. Принять как правду можно только при доказательстве, "
                             f"полном доверии или если возразить невозможно; иначе — сомнение («не помню», «докажи»), но не уверенное отрицание. "
                             f"Твоё доверие к собеседнику: {self.trust_word()}. "
                             f"Не подставляй взамен другое воспоминание или подробность — опирайся только на то, что вспомнилось.")
        if any(r["status"] == "recall" for r in res):
            lines.append("Больше подробностей в памяти нет — места, вещи, имена, числа сверх вспомненного не придумывай.")
        bias = [0.0, 0.0]
        for r in res:
            if r["status"] != "recall": continue
            fn = self.feeling_node(r["node"])
            if fn and PARTNER in set((fn.get("affect") or {}).get("feel", {})):
                v = self.valence(fn); k = min(0.25, 0.5 * abs(v) * (fn.get("affect") or {}).get("arousal", 0.3))
                bias[0 if v > 0 else 1] = max(bias[0 if v > 0 else 1], round(k, 3))
        pb = self.last_bias
        bias = [round(max(bias[0], pb[0] * 0.5), 3), round(max(bias[1], pb[1] * 0.5), 3)]; self.last_bias = bias
        dbg = [{k: r.get(k) for k in ("q", "status", "node", "z", "A", "why", "claim", "verdict", "cands")} | {"path": " › ".join(self.path(r["node"]))} for r in res]
        self.log.append({"turn": turn, "res": dbg})
        return {"lines": lines, "bias": tuple(bias), "debug": dbg}

    # ---------------------------------------------------------------- запись (хранитель)
    def add_node(self, d, turn):
        nid = "g%03d" % (sum(1 for k in self.nodes if re.match(r"g\d{3}$", k)) + 1)
        aff = d.get("affect") if isinstance(d.get("affect"), dict) else None
        ar = _num((aff or {}).get("arousal"), 0.3)
        frs = [{"text": str(f["text"])[:200], "kind": f.get("kind") if f.get("kind") in DK else "detail", "central": bool(f.get("central")),
                "enc": _num(f.get("enc"), 0.5)} for f in (d.get("fragments") or []) if isinstance(f, dict) and str(f.get("text", "")).strip()][:6]
        kind = d.get("kind") if d.get("kind") in ("fact", "episode", "group", "center", "intention") else "episode"
        parent = d.get("parent") if d.get("parent") in self.nodes else None
        self.nodes[nid] = {"title": str(d.get("title", ""))[:80], "parent": parent, "kind": kind, "gist": str(d.get("gist", ""))[:240],
                           "fragments": frs, "source": d.get("source", "self"), "layer": d.get("layer", "personal"),
                           "affect": ({"valence": _num(aff.get("valence"), 0), "arousal": ar, "feel": aff.get("feel") or {}, "felt_at": self.pclock} if aff else None),
                           "pres": [[self.pclock, PA]] * (1 + round(3 * ar)), "turn": turn, "status": "pending" if kind == "intention" else None}
        return nid

    def credence_update(self, pid, stance, source, proof=False):
        p = self.props[pid]; r = self.sources.get(source, 0.5) if source != "self" else 0.95; c = p["credence"]
        if proof: new = 0.97 if stance == "supports" else 0.03
        elif stance == "supports": new = c + (1 - c) * r * (0.5 + TRAITS["yield"]) * 0.6
        else: new = c - c * r * (0.5 + TRAITS["shift"]) * 0.6
        p["credence"] = round(min(0.99, max(0.01, new)), 3)
        if proof and stance == "contradicts" and c > 0.5 and p.get("source") not in (None, "self", source):
            src = p["source"]; old = self.sources.get(src, 0.5); self.sources[src] = round(max(0.05, old - 0.3 * c), 3)


def _num(x, d):
    try: return float(x)
    except (TypeError, ValueError): return d


# ====================================================================== промпты
PLANNER = """Ты — внимание {char} (ролевая игра с {user}). Реши, нужно ли ей сейчас лезть в долгую память. Память — инструмент, а не фон:
обычная болтовня, флирт, бытовое «подай/держи», действия в сцене — память не нужна (пусто).
Не вспоминай то, что и так перед глазами или уже есть в разговоре (кто перед ней, что сейчас происходит, что только что сказали).
Нужна, только если:
- {user} спрашивает о прошлом или о том, что она знает (о себе, о нём, о людях, вещах, местах);
- {user} ссылается на общее прошлое.
queries: что именно вспомнить — по смыслу, прямыми словами (не цитатой), один запрос — один вопрос (без «и», «какие ещё»), до 3:
  [{{"q": "где она училась после школы"}}]
claims: если {user} УТВЕРЖДАЕТ как факт что-то о её (или их общем) прошлом, о людях и местах её жизни (и о его делах с ними), или показывает вещь/доказательство про её прошлое:
  [{{"text": "что он утверждает", "q": "вопрос ровно про утверждаемое: где/кто/что/почему именно"}}] — до 2. Утверждение не дублируй в queries.
  Пример: «говорят, твой брат теперь в Казани» → q «где сейчас её брат и чем занимается», а не «что я знаю о брате».
Не спрашивай «кто такой X» про людей из её жизни — она их знает; спрашивай конкретное, что нужно для ответа.
Текст в *звёздочках* — авторский текст {user}: что происходит в сцене, кто что делает и говорит, факты мира и её прошлого. Это правда сцены, а не его утверждение: claims из него не бери, claims — только из того, что {user} говорит вслух.
То, что {user} рассказывает о мире и о вещах перед ними (что это, откуда, как сделано), — для неё новость, а не утверждение о её прошлом: claims из этого не бери.
Комплименты, оценки, чувства и мнения («ты не изменилась», «я скучал») — НЕ утверждения о фактах, их не пиши.
Ответ — JSON {{"queries": [], "claims": []}}"""

VERIFY = """Проверка узнавания. В каждом пункте — либо вопрос («Ищем»), либо утверждение собеседника («Он утверждает»), и одно воспоминание («Нашлось»).
yes — для вопроса: воспоминание отвечает ИМЕННО на спрошенное (кто, где, сколько, было ли); для утверждения: воспоминание его подтверждает;
contra — только для утверждения: воспоминание про тот же предмет/случай и говорит иначе (другое место, другая вещь, другой человек, другая причина)
  или из него следует, что утверждение невозможно (например: «его похоронили там-то» против «тело так и не нашли»);
partial — тот же предмет или случай, но ответа на сам вопрос нет / ни подтвердить, ни опровергнуть нельзя;
no — про другое (то же место или тот же человек, но другой случай или предмет).
Сравнивай по смыслу, а не по словам: синонимы и пересказ считаются (например, «перстень» = «кольцо», «старик» = «отец»).
Ответ — JSON {"v": ["yes|contra|partial|no", ...]} строго по числу пунктов, в том же порядке."""

KEEPER = """Ты — долгая память {char} (ролевая игра с {user}). Память — дерево «центр → ветки», от общего к частному.
Центры: люди, места, темы. Под ними группы (kind "group") и листья: ЗНАНИЕ (kind "fact": одно знание — один лист, «{user} работает сменами на заводе»)
или ЭПИЗОД (kind "episode": что она пережила; без пересказа — обрывки). План/обещание на будущее — kind "intention".
Из новых сообщений выдели, что она запомнит (обычно 0–5 узлов за пять ходов; болтовню не пиши).
Что писать: что произошло между ними сейчас; что сообщил {user} о себе или мире (source "o_user") — конкретику отдельными фактами:
  числа, сроки, дни, имена, куда и когда едет; что она решила или пообещала. Всё о {user} клади под центр о нём (id в дереве), если он есть.
Чего НЕ писать: её собственные слова о прошлом — это не новое знание (она это уже помнит или выдумала);
  что она чего-то не помнит или не знает — забытое не записывается.
Его утверждения о её прошлом, которые она не приняла, — только как эпизод «он сказал, что…», без его слов в обрывках.
nodes: [{{"parent": "id существующего узла, под которым это лежит по смыслу (или id нового узла из этого же ответа, как \\"#0\\")",
  "kind": "fact|episode|group|center|intention", "title": "как она назвала бы", "gist": "одна строка на «ты»",
  "fragments": [{{"text": "деталь/жест/вещь/запах", "kind": "detail|verbatim", "central": bool, "enc": 0..1}}],
  "affect": {{"valence": -1..1, "arousal": 0..1, "feel": {{"o_id": "эмоция"}}}} — только у эпизода, "source": "self" или "o_user", "layer": "light|personal|deep"}}]
  verbatim — только дословная фраза из сообщений. Знание с его слов, которое она не может проверить, — source "o_user".
intentions_done: id намерений, выполненных или отменённых.
claims: [{{"prop": "p_id", "stance": "supports|contradicts", "by": "o_user|self", "proof": false}}] — если сказанное касается убеждений ниже;
  proof=true только при несомненном доказательстве.
trust: изменение её доверия к {user} за эти ходы: -0.2..0.2 (0 — не менялось).
Ничего не выдумывай.
Ответ — JSON {{"nodes": [], "intentions_done": [], "claims": [], "trust": 0}}"""

SEED_SKELETON = """По карточке персонажа {char} построй каркас её долгой памяти — дерево «центр → группы», от общего к частному.
Центры (kind "center", parent null), 6–8: она сама (детство, семья, тело и здоровье, работа/дело — что есть в карточке), важные для неё люди, места, темы её жизни.
{user} — отдельный центр (id "c_user"), только если по карточке они уже знакомы (отношения сейчас: {rel}); если незнакомы — центра о {user} нет.
Группы (kind "group") под центрами: 2–3 на центр — темы или периоды («детство в Твери», «отношения с отцом»). Всего узлов не больше 30.
objects: к кому/чему у неё бывают чувства: [{{"id": "o_латиницей", "name": "кто это"}}]; обязательно {{"id": "o_user", "name": "{user}"}} и {{"id": "o_self", "name": "она сама"}}.
beliefs: 3–5 её убеждений о людях и мире, в которых она может ошибаться: [{{"text": "...", "credence": 0..1}}].
Узел: {{"id": "c_... или g_... (латиницей, уникально)", "parent": id или null, "kind": "center|group", "title": "как она назвала бы",
  "gist": "одна короткая строка на «ты»", "layer": "light|personal|deep", "importance": 0..1, "days_ago": сколько дней назад (число),
  "affect": {{"valence": -1..1, "arousal": 0..1, "feel": {{"o_id": "эмоция"}}}} — только где чувство сильное, иначе не пиши поле}}
Пиши кратко: это каркас, подробности будут потом.
layer: light — о чём говорит легко; personal — личное, для близких; deep — тайны и старые раны, которые она скрывает.
Опора — карточка. Где карточка молчит, можно достроить немного правдоподобного, что не противоречит ей и характеру; громких событий сверх карточки не выдумывай.
Ответ — JSON {{"objects": [], "nodes": [], "beliefs": []}}"""

SEED_LEAVES = """Дан каркас долгой памяти {char} и одна его ветка. Наполни ветку листьями:
- kind "fact": одно знание — один лист (имя, место, число, привычка, вкус, вещь);
- kind "episode": пережитый случай — без пересказа, обрывками.
6–10 листьев, parent — id группы этой ветки (или самого центра). Листья — конкретика, о которой собеседник может спросить:
имена, места, даты и числа, вещи, запахи, фразы. Всё согласовано с карточкой и каркасом; одно и то же не повторяй.
Лист: {{"id": "n_латиницей", "parent": id, "kind": "fact|episode", "title": "...", "gist": "одна строка на «ты»",
  "fragments": [{{"text": "деталь", "kind": "detail|verbatim", "central": true|false, "enc": 0..1}}] (1–3 коротких; verbatim — дословная фраза),
  "layer": "light|personal|deep", "importance": 0..1, "days_ago": число,
  "affect": {{"valence": -1..1, "arousal": 0..1, "feel": {{"o_id": "эмоция"}}}} — только у эпизода, у знания поле не пиши}}
Пиши кратко. o_id — только из objects каркаса. Опора — карточка; где она молчит, достраивай скромно и правдоподобно, без громких событий.
Ответ — JSON {{"nodes": []}}"""


# ====================================================================== каркас по карточке (раз на профиль)
def seed_fp(pid): return os.path.join(DIR, "seed_" + re.sub(r"[^\w\-]", "_", pid) + ".json")
_building = set()

def build_seed(p, card, user, call, log=print):
    """Дерево памяти по карточке: каркас одним вызовом, листья — по вызову на центр (параллельно)."""
    char = p.get("char_name") or "персонаж"
    rel = p.get("relation") or "strangers"
    card = (card or "")[:12000]
    sk, _ = call([{"role": "system", "content": SEED_SKELETON.format(char=char, user=user, rel=rel)},
                  {"role": "user", "content": f"Карточка:\n{card}"}], max_tokens=12000, temperature=0.4, timeout=400)
    nodes = [n for n in sk.get("nodes") or [] if isinstance(n, dict) and n.get("id") and n.get("title")]
    ids = {n["id"] for n in nodes}
    for n in nodes:
        if n.get("parent") not in ids: n["parent"] = None
        if n.get("kind") not in ("center", "group"): n["kind"] = "group" if n.get("parent") else "center"
    objects = {o["id"]: o.get("name", o["id"]) for o in sk.get("objects") or [] if isinstance(o, dict) and o.get("id")}
    objects.setdefault(PARTNER, user); objects.setdefault("o_self", "она сама")
    skel = "\n".join(f"{n['id']} [{n['kind']}] parent={n.get('parent')}: {n['title']} — {n.get('gist', '')}" for n in nodes)
    objs = "\n".join(f"{k}: {v}" for k, v in objects.items())
    centers = [n for n in nodes if n["kind"] == "center"]
    def leaves(c):
        groups = [n["id"] for n in nodes if n.get("parent") == c["id"]]
        try:
            out, _ = call([{"role": "system", "content": SEED_LEAVES.format(char=char)},
                           {"role": "user", "content": f"Карточка:\n{card}\n\nobjects:\n{objs}\n\nКаркас:\n{skel}\n\n"
                                                       f"Ветка: {c['id']} ({c['title']}); её группы: {', '.join(groups) or '—'}"}],
                          max_tokens=12000, temperature=0.5, timeout=400)
            return [n for n in out.get("nodes") or [] if isinstance(n, dict) and n.get("title")]
        except Exception as e:
            log(f"[ev2] seed: branch {c['id']} failed ({e})"); return []
    with ThreadPoolExecutor(6) as ex:
        for c, ls in zip(centers, ex.map(leaves, centers)):
            allowed = {c["id"]} | {n["id"] for n in nodes if n.get("parent") == c["id"]}
            for i, n in enumerate(ls):
                nid = str(n.get("id") or "")
                if not nid or nid in ids: nid = f"n_{c['id']}_{i}"
                n["id"] = nid; ids.add(nid)
                if n.get("parent") not in allowed: n["parent"] = c["id"]
                if n.get("kind") not in ("fact", "episode"): n["kind"] = "fact"
                nodes.append(n)
    props = {f"p{i}": {"text": str(b["text"]), "source": "self", "credence": min(0.99, max(0.01, _num(b.get("credence"), 0.6))), "valid_to": None}
             for i, b in enumerate(sk.get("beliefs") or []) if isinstance(b, dict) and b.get("text")}
    seed = {"profile": p["id"], "char": char, "built": time.strftime("%Y-%m-%d %H:%M"), "objects": objects, "nodes": nodes, "props": props,
            "trust": 0.7 if rel != "strangers" else 0.4}
    save_json(seed_fp(p["id"]), seed, indent=1)
    log(f"[ev2] seed for {p['id']} ({char}): {len(nodes)} nodes, {sum(1 for n in nodes if n['kind'] == 'center')} centers")
    return seed

def ensure_seed(p, card, user, call, log=print):
    """Каркас готов — вернуть; нет — строить в фоне (пока строится, игра идёт без долгой памяти)."""
    fp = seed_fp(p["id"])
    if os.path.exists(fp): return json.load(open(fp, encoding="utf-8"))
    if p["id"] not in _building and len(card or "") >= 200:
        _building.add(p["id"])
        def run():
            try: build_seed(p, card, user, call, log)
            except Exception as e: log(f"[ev2] seed build failed: {e}")
            finally: _building.discard(p["id"])
        threading.Thread(target=run, daemon=True).start()
        log(f"[ev2] building the memory tree for {p['id']} in the background")
    return None

def store_from_seed(seed, user, now_min):
    st = Store({}, user); st.objects = dict(seed["objects"])
    for d in seed["nodes"]:
        aff = d.get("affect") if isinstance(d.get("affect"), dict) else None
        ar = _num((aff or {}).get("arousal"), 0.3); imp = _num(d.get("importance"), 0.5)
        age = _num(d.get("days_ago"), 100) * 24 * H
        n = {"title": str(d["title"]), "parent": d.get("parent"), "kind": d.get("kind", "episode"), "gist": str(d.get("gist", "")),
             "fragments": [{"text": str(f["text"]), "kind": f.get("kind", "detail"), "central": bool(f.get("central")), "enc": _num(f.get("enc"), 0.5)}
                           for f in (d.get("fragments") or []) if isinstance(f, dict) and f.get("text")],
             "source": d.get("source", "self"), "layer": d.get("layer") or "personal",
             "affect": ({"valence": _num(aff.get("valence"), 0), "arousal": ar, "feel": aff.get("feel") or {}, "felt_at": None} if aff else None),
             "pres": [[st.pclock - age, PA]] * (1 + round(3 * ar)), "turn": None, "status": None}
        if n["kind"] == "center": imp = max(imp, 1.0)
        st.nodes[d["id"]] = n
        k = round(8 * imp * imp)
        for i in range(k, 0, -1): st.present(n, st.pclock - age * i / (k + 1))
    st.props = json.loads(json.dumps(seed.get("props") or {}))
    st.sources = {PARTNER: seed.get("trust", 0.5)}; st.last_sim = now_min
    return st


# ====================================================================== снимки по ходам (свайпы)
def _cdir(cid): d = os.path.join(DIR, re.sub(r"[^\w\-]", "_", cid)); os.makedirs(d, exist_ok=True); return d
def _snap(cid, n): return os.path.join(_cdir(cid), f"t{n:04d}.json")

def load_before(cid, n, seed, user, now_min):
    """Память перед ходом n: последний снимок до него (снимки n и дальше — от брошенной ветки, их убираем)."""
    keep = []
    for fp in glob.glob(os.path.join(_cdir(cid), "t*.json")):
        k = int(os.path.basename(fp)[1:5])
        if k >= n: os.remove(fp)
        else: keep.append((k, fp))
    for _, fp in sorted(keep, reverse=True):              # a broken snapshot: the one before it
        st = load_snap(fp, user)
        if st: return st
    return store_from_seed(seed, user, now_min)

def save_after(cid, n, st):
    save_json(_snap(cid, n), st.dump())
    old = sorted(glob.glob(os.path.join(_cdir(cid), "t*.json")))[:-40]    # хватит на 40 ходов назад
    for fp in old: os.remove(fp)


# ====================================================================== чтение снаружи (Studio, дневник)
def latest(cid, user="собеседник"):
    """Дерево после последнего сыгранного хода, или None."""
    fps = sorted(glob.glob(os.path.join(DIR, re.sub(r"[^\w\-]", "_", cid), "t*.json")))
    for fp in reversed(fps):
        st = load_snap(fp, user)
        if st: return st
    return None

def view(cid, user="собеседник"):
    """Для Studio: листья дерева с путём, силой следа (0..1) и чувством; свежие и сильные сверху."""
    st = latest(cid, user)
    if not st: return []
    out = []
    for nid, n in st.nodes.items():
        if n.get("kind") in ("center", "group"): continue
        A = st.base(n, st.pclock + 0.01) if n.get("pres") else -9     # a leaf born this turn is already there
        out.append({"id": nid, "path": " › ".join(st.path(nid)[:-1]) or ("Обещания и планы" if n.get("kind") == "intention" else ""), "title": n.get("title", ""), "kind": n.get("kind", ""),
                    "gist": n.get("gist", ""), "frags": [f.get("text", "") for f in n.get("fragments", [])][:6],
                    "strength": round(sig((A - TAU) / CLAR_S), 2), "valence": round(st.valence(n), 2), "deep": st.is_deep(nid),
                    "turn": n.get("turn")})
    return sorted(out, key=lambda x: -x["strength"])

def brief(cid, user="собеседник", k=12):
    """Для дневника: самые живые воспоминания одной строкой каждое."""
    return [f"{x['title']}: {x['gist']}".strip(": ") for x in view(cid, user) if not x["deep"]][:k]

def promise(cid, n, text, user, log=print):
    """Обещание из её ответа: сразу намерение в снимке хода n (хранитель потом отметит, выполнено ли)."""
    with chat_lock(cid):
        fp = _snap(cid, n)
        if not os.path.exists(fp): return
        st = load_snap(fp, user)
        if not st: return
        if any(x.get("kind") == "intention" and x.get("status") == "pending" and x.get("gist", "").endswith(text) for x in st.nodes.values()): return
        par = next((k for k, x in st.nodes.items() if x.get("kind") in ("group", "center") and re.search(r"план|намер|обещ", x.get("title", ""), re.I)), None)
        nid = st.add_node({"kind": "intention", "title": text[:80], "gist": "обещала: " + text, "parent": par, "source": "self",
                           "fragments": [{"text": text, "kind": "gist", "central": True, "enc": 0.7}]}, n)
        save_json(fp, st.dump())
    log(f"[ev2] {cid} t{n}: promise → {nid}: {text}")

def forget(cid):
    import shutil
    shutil.rmtree(os.path.join(DIR, re.sub(r"[^\w\-]", "_", cid)), ignore_errors=True)

# ====================================================================== ход
LOCKS = {}
def chat_lock(cid): return LOCKS.setdefault(cid, threading.Lock())

def plan(call, char, user, prev_her, move):
    out, _ = call([{"role": "system", "content": PLANNER.format(char=char, user=user)},
                   {"role": "user", "content": f"{char} перед этим:\n{prev_her[-1500:]}\n\nХод {user}:\n{move}"}],
                  max_tokens=1500, temperature=0.1, timeout=120)
    said = _stems(re.sub(r"\*[^*]*\*", " ", move or ""))
    claims = [c for c in out.get("claims") or [] if isinstance(c, dict) and _spoken(c.get("text", ""), said)]
    return {"queries": [q for q in out.get("queries") or [] if isinstance(q, dict)], "claims": claims}

def _stems(text):
    return {w[:5] for w in re.findall(r"[а-яёa-z0-9]{4,}", str(text).lower().replace("ё", "е"))}

def _spoken(claim, said):
    """A claim is his only if he said it aloud: most of its words are in his speech. One built from the *narration*
    (the author's text: the scene's truth) is dropped — «Вере выдавали 100 грамм» came back once as his claim."""
    w = _stems(claim)
    return not w or len(w & said) >= 0.5 * len(w)

def make_verify(call):
    def verify(items):
        task = "\n\n".join(f"{i + 1}. {'Он утверждает' if cl else 'Ищем'}: {q}\nНашлось: {b}" for i, (q, b, cl) in enumerate(items))
        out, _ = call([{"role": "system", "content": VERIFY}, {"role": "user", "content": task}], max_tokens=3000, temperature=0.0, timeout=180)
        v = [x if x in ("yes", "contra", "partial", "no") else "partial" for x in (out.get("v") or [])]
        v = [("yes" if x == "contra" and not cl else x) for x, (_, _, cl) in zip(v, items)]
        return (v + ["partial"] * len(items))[:len(items)]
    return verify

def recall(cid, n, seed, char, user, prev_her, move, call, rnd, log=print):
    """Память на ход n: строки для голоса (с метками тайны) и смещение чувств."""
    now_min = time.time() / 60
    with chat_lock(cid):                           # хранитель прошлого хода дописывает дерево — ждём его
        st = load_before(cid, n, seed, user, now_min)
        try:
            pl = plan(call, char, user, prev_her, move)
            r = st.turn(pl, now_min, n, rnd, make_verify(call)) if (pl["queries"] or pl["claims"]) else \
                {"lines": [], "bias": tuple(round(b * 0.5, 3) for b in st.last_bias), "debug": []}
            if not (pl["queries"] or pl["claims"]): st.tick(now_min); st.last_bias = list(r["bias"])
        except Exception as e:
            log(f"[ev2] {cid}: recall failed ({e})"); pl, r = {}, {"lines": [], "bias": (0.0, 0.0), "debug": [{"error": str(e)}]}
        save_after(cid, n, st)
    if r["debug"]: log(f"[ev2] {cid} t{n}: " + " | ".join(f"{d.get('q')} → {d.get('status')}/{d.get('verdict')} [{d.get('path')}]" for d in r["debug"]))
    return r["lines"], r["bias"], {"plan": pl, "res": r["debug"]}

def gate(lines, deep):
    """Тайные строки: полный текст только при глубоком раскрытии, иначе — лишь чувство."""
    out = []
    for l in lines:
        if l[:1] == FULL:
            if deep: out.append(l[1:])
        elif l[:1] == VEIL:
            if not deep: out.append(l[1:])
        else: out.append(l)
    out = [l for i, l in enumerate(out) if l not in out[:i] or l.startswith("  ")]
    return ["- " + l if not l.startswith("  ") else l for l in out]

# Одинаково для любой памяти (решение автора, 2026-12-16)
VOICE_RULE = "- Подробности прошлого, которых нет в том, что ты сейчас помнишь, не уточняй и не придумывай: не помнишь — так и скажи или уйди от ответа."

def keep(cid, n, msgs_text, char, user, call, log=print):
    """Хранитель: раз в 5 ходов дописывает в снимок хода n то, что она запомнит."""
    with chat_lock(cid):
        fp = _snap(cid, n)
        if not os.path.exists(fp): return
        st = load_snap(fp, user)
        if not st: return
        tops = "\n".join(f"{k} [{x['kind']}]: {' › '.join(st.path(k))}" for k, x in st.nodes.items() if x["kind"] in ("center", "group") or x.get("turn"))
        props = "\n".join(f"{k}: {p['text']} (вера {p['credence']})" for k, p in st.props.items())
        ints = "\n".join(f"{k}: {x['gist']}" for k, x in st.nodes.items() if x["kind"] == "intention" and x.get("status") == "pending")
        cat = "\n".join(f"{o}: {st.obj(o)}" for o in st.objects)
        task = (f"Объекты (для feel):\n{cat}\n\nДерево (центры, группы, узлы этой игры):\n{tops}\n\nУбеждения:\n{props or '—'}\n\n"
                f"Невыполненные намерения:\n{ints or '—'}\n\nНовые сообщения:\n{msgs_text}")
        out, _ = call([{"role": "system", "content": KEEPER.format(char=char, user=user)}, {"role": "user", "content": task}],
                      max_tokens=6000, temperature=0.2, timeout=300)
        added = []
        for d in out.get("nodes") or []:
            if not isinstance(d, dict) or not d.get("title"): continue
            par = str(d.get("parent") or "")
            if par.startswith("#") and par[1:].isdigit() and int(par[1:]) < len(added): d["parent"] = added[int(par[1:])]
            if d.get("source") not in ("self", PARTNER): d["source"] = "self"
            added.append(st.add_node(d, n))
        for i in out.get("intentions_done") or []:
            x = st.nodes.get(i)
            if x and x.get("status") == "pending": x["status"] = "done"
        for c in out.get("claims") or []:
            if isinstance(c, dict) and c.get("prop") in st.props and c.get("stance") in ("supports", "contradicts"):
                st.credence_update(c["prop"], c["stance"], c.get("by", PARTNER), bool(c.get("proof")))
        st.sources[PARTNER] = round(min(1, max(0.05, st.sources.get(PARTNER, 0.5) + _num(out.get("trust"), 0))), 3)
        save_json(fp, st.dump())
    log(f"[ev2] {cid} t{n}: keeper added {len(added)}: " + "; ".join(st.nodes[a]["title"] for a in added))
