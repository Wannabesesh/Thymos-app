# Phone access: Studio is open to the home network, but a request that does not come from this PC needs the cookie
# thymos_access=<token>. The phone gets it by scanning the QR in Studio → «Телефон» (GET /pair?k=<token>).
# «Сбросить доступ» makes a new token: every paired phone is out. The token lives in studio/access.json (not in git).
import hmac, json, os, secrets

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "access.json")
COOKIE = "thymos_access"

def _save(tok):
    tmp = PATH + ".tmp"                                  # whole or not at all: a broken file would lock every phone out
    with open(tmp, "w", encoding="utf-8") as f: json.dump({"token": tok}, f)
    os.replace(tmp, PATH)
    return tok

def token():
    """The current token; made on first use."""
    try:
        tok = json.load(open(PATH, encoding="utf-8")).get("token")
        if tok: return tok
    except (OSError, ValueError):
        pass
    return _save(secrets.token_urlsafe(32))

def reset():
    return _save(secrets.token_urlsafe(32))

def valid(tok):
    return bool(tok) and hmac.compare_digest(str(tok).encode(), token().encode())

def allowed(cookie_header):
    """Does the Cookie header carry the current token?"""
    for part in (cookie_header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE and valid(v): return True
    return False

def pair_cookie(tok):
    return f"{COOKIE}={tok}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax"
