# Web Push to the installed app (the phone): «she wrote first». Keys and subscriptions stay on this PC (studio/local/,
# never in git). pywebpush is imported only when a push is sent: without it Studio and the chat work, just silently.
import json, os, base64

ROOT = os.path.dirname(os.path.abspath(__file__))
LOCAL = os.path.join(ROOT, "local")
STORE = os.path.join(LOCAL, "push.json")          # {"public": b64url, "subs": [subscription, ...]}
PEM = os.path.join(LOCAL, "push_vapid.pem")
CLAIMS = {"sub": "mailto:thymos@localhost.invalid"}   # the push service wants a contact; no personal address is sent


def payload(chat, text, show_text):
    body = " ".join(str(text or "").split())
    if len(body) > 140: body = body[:139].rstrip() + "…"
    return {"title": chat.get("name") or "Thymos", "body": body if show_text else "новое сообщение",
            "url": f"/#chat/{chat['id']}", "tag": chat["id"]}


def _load():
    try:
        with open(STORE, encoding="utf-8") as f: return json.load(f)
    except Exception: return {"subs": []}

def _write(d):
    os.makedirs(LOCAL, exist_ok=True)
    tmp = STORE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(d, f, indent=1)
    os.replace(tmp, STORE)

def public_key():
    """The VAPID public key the page subscribes with (made once, on first use)."""
    d = _load()
    if d.get("public") and os.path.exists(PEM): return d["public"]
    from py_vapid import Vapid
    from cryptography.hazmat.primitives import serialization
    v = Vapid(); v.generate_keys()
    os.makedirs(LOCAL, exist_ok=True)
    with open(PEM, "wb") as f: f.write(v.private_pem())
    raw = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    d["public"] = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
    d["subs"] = []                                   # old subscriptions belong to the old key
    _write(d)
    return d["public"]

def subscribe(sub):
    if not isinstance(sub, dict) or not sub.get("endpoint"): raise ValueError("нет подписки")
    d = _load()
    d["subs"] = [s for s in d.get("subs", []) if s.get("endpoint") != sub["endpoint"]] + [sub]
    _write(d)
    return {"ok": True, "count": len(d["subs"])}

def send_all(data):
    """Send to every subscribed device; dead subscriptions (404/410) are dropped. -> how many got it."""
    d = _load()
    if not d.get("subs") or not os.path.exists(PEM): return 0
    from pywebpush import webpush, WebPushException
    sent, alive = 0, []
    for s in d["subs"]:
        try:
            webpush(subscription_info=s, data=json.dumps(data, ensure_ascii=False), vapid_private_key=PEM,
                    vapid_claims=dict(CLAIMS), ttl=6 * 3600)
            sent += 1; alive.append(s)
        except WebPushException as e:
            code = getattr(getattr(e, "response", None), "status_code", None)
            if code not in (404, 410): alive.append(s)
            print("push:", code, str(e)[:160])
        except Exception as e:
            alive.append(s); print("push:", type(e).__name__, str(e)[:160])
    if len(alive) != len(d["subs"]): d["subs"] = alive; _write(d)
    return sent
