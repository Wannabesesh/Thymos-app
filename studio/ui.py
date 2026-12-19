# Thymos Studio: the chat app and the Studio page (games, characters, memory, the core). Run start.sh / start.bat, open http://127.0.0.1:7860
# The image generator (Anima / sd-cli), illustrations, chat photos and portraits were removed in this build.
import json, os, re, sys, subprocess, threading, time, datetime, urllib.parse
for _st in (sys.stdout, sys.stderr):              # a console or log in cp1251/ascii must not kill Studio on «→» or «ё»
    try: _st.reconfigure(errors="replace")
    except Exception: pass
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "out")
LOCAL_CFG = os.path.join(ROOT, "config.local.json")      # per-machine settings: quiet hours, push text, mdns_name
def lan_ip():
    """This PC's address in the home network (a UDP "connect" sends nothing, it only picks the route)."""
    import socket
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as so:
            so.connect(("10.255.255.255", 1)); return so.getsockname()[0]
    except OSError:
        return ""

def local_cfg():
    try: return json.load(open(LOCAL_CFG, encoding="utf-8"))
    except Exception: return {}
HOST = "0.0.0.0"           # open to the home network; anything not from this PC needs the QR cookie (access.py)
PORT = int(os.environ.get("ANIMA_PORT", 7860))
try: VERSION = open(os.path.join(ROOT, "..", "VERSION"), encoding="utf-8").read().strip()
except OSError: VERSION = "dev"
os.makedirs(OUT, exist_ok=True)

sys.path.insert(0, ROOT)
import studio_api
import chat as CHAT          # Thymos's own chat (the phone app)
import push as PUSH          # Web Push to the installed app
import access                # the phone's QR cookie
import model_cfg             # «Модель»: provider, model, key

# Windows Job object with KILL_ON_JOB_CLOSE: when this process dies in ANY way (window closed, killed, crash),
# Windows closes the job handle and kills every child in it — the core never outlives the UI.
JOB_HANDLE = None
def _make_job():
    global JOB_HANDLE
    if os.name != "nt": return
    import ctypes
    from ctypes import wintypes, Structure, c_int64, c_uint32, c_size_t, c_ulonglong, sizeof, byref
    class BASIC(Structure):
        _fields_ = [("PerProcessUserTimeLimit", c_int64), ("PerJobUserTimeLimit", c_int64), ("LimitFlags", c_uint32),
                    ("MinimumWorkingSetSize", c_size_t), ("MaximumWorkingSetSize", c_size_t), ("ActiveProcessLimit", c_uint32),
                    ("Affinity", c_size_t), ("PriorityClass", c_uint32), ("SchedulingClass", c_uint32)]
    class IO(Structure):
        _fields_ = [(n, c_ulonglong) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                               "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]
    class EXT(Structure):
        _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO), ("ProcessMemoryLimit", c_size_t),
                    ("JobMemoryLimit", c_size_t), ("PeakProcessMemoryUsed", c_size_t), ("PeakJobMemoryUsed", c_size_t)]
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    h = k.CreateJobObjectW(None, None)
    info = EXT(); info.BasicLimitInformation.LimitFlags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if h and k.SetInformationJobObject(h, 9, byref(info), sizeof(info)):  # 9 = JobObjectExtendedLimitInformation
        JOB_HANDLE = (k, h)

def bind_child(proc):
    if JOB_HANDLE:
        k, h = JOB_HANDLE
        try: k.AssignProcessToJobObject(h, int(proc._handle))
        except Exception: pass

try: _make_job()
except Exception: JOB_HANDLE = None

# ---------------------------------------------------------------- the Thymos core (proxy.py) control
import atexit, collections, urllib.request
KRP = studio_api.KRP                                    # the core's folder (THYMOS_CORE or ../core)
from shared import api_key, key_ready, provider_of, write_json

def clamp(v, lo, hi, default, cast=int):
    try: return max(lo, min(hi, cast(v)))
    except Exception: return default
PX = {"proc": None, "started": None, "log": collections.deque(maxlen=400)}

krp_cfg = studio_api.cfg

def http_ok(url, timeout=1.5):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r: return r.status == 200, r.read()
    except Exception: return False, b""

def px_running():
    p = PX["proc"]; return p is not None and p.poll() is None

def px_start():
    if px_running(): return "уже запущен"
    c = krp_cfg()
    if http_ok(f"http://127.0.0.1:{c['port']}/v1/models")[0]:
        return f"порт {c['port']} уже занят: прокси запущен где-то ещё (start.bat?)"
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    p = subprocess.Popen([sys.executable, "-u", "proxy.py"], cwd=KRP, env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    bind_child(p)
    PX.update(proc=p, started=time.time())
    PX["log"].append(f"--- запуск {datetime.datetime.now():%H:%M:%S} ---")
    def pump():
        for line in iter(p.stdout.readline, b""):
            PX["log"].append(line.decode("utf-8", "replace").rstrip())
        PX["log"].append(f"--- процесс завершился (код {p.wait()}) ---")
    threading.Thread(target=pump, daemon=True).start()
    return None

def px_stop():
    p = PX["proc"]
    if p and p.poll() is None:
        p.terminate()
        try: p.wait(5)
        except Exception: p.kill()
    PX["proc"] = None

atexit.register(px_stop)

# ---------------------------------------------------------------- the memory model (~2 GB, fetched once by fastembed)
MEM_MODEL = {"state": "missing", "error": None}
def memory_model_cached(models_dir):
    """Is the embedding model already on disk (an interrupted download leaves folders without model.onnx)?"""
    for _, _, files in os.walk(models_dir):
        if "model.onnx" in files: return True
    return False

def memory_model_warm():
    """First start: fetch the memory model in a separate process (Studio itself never holds 2 GB), so the first turn
    does not stall for minutes. The core loads it from the same folder when it needs it."""
    if memory_model_cached(os.path.join(KRP, "ev2_models")):
        MEM_MODEL["state"] = "ready"; return
    MEM_MODEL["state"] = "loading"
    print("Скачиваю модель памяти (~2 ГБ), один раз. Чат уже можно открыть, первый ход подождёт загрузку.")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, "-c", "import ev2mem; ev2mem.model()"], cwd=KRP, env=env, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode == 0:
        MEM_MODEL["state"] = "ready"; print("Модель памяти готова.")
    else:
        MEM_MODEL.update(state="error", error=r.stderr.decode("utf-8", "replace")[-400:])
        print("Модель памяти не скачалась (ядро попробует ещё раз при первом ходе):", MEM_MODEL["error"])

def px_status():
    c = krp_cfg()
    up, _ = http_ok(f"http://127.0.0.1:{c['port']}/v1/models?probe=studio")
    ol, tags = http_ok("http://127.0.0.1:11434/api/tags")
    sensor = False
    if ol:
        try: sensor = any(m.get("name", "").startswith(c["sensor_model"]) for m in json.loads(tags).get("models", []))
        except Exception: pass
    key_ok = key_ready(c["upstream"])             # the same lookup the core does; Ollama needs no key
    return {"owned": px_running(), "reachable": up, "uptime": round(time.time() - PX["started"]) if px_running() else None,
            "pid": PX["proc"].pid if px_running() else None, "ollama": ol, "sensor": c.get("sensor", "cloud"), "sensor_model": c["sensor_model"], "sensor_ok": sensor,
            "key_ok": key_ok, "port": c["port"], "voice": c["upstream"]["model"], "provider": provider_of(c["upstream"])["name"],
            "config": {"auto_profiles": c.get("auto_profiles", True), "max_gap_h": c.get("max_gap_h", 72),
                       "temperature": c["upstream"].get("temperature", 0.8), "max_tokens": c["upstream"].get("max_tokens", 2500),
                       "user_name": c.get("user_name", "")}}

def px_set_config(d):
    path = os.path.join(KRP, "config.json"); c = krp_cfg()
    if "auto_profiles" in d: c["auto_profiles"] = bool(d["auto_profiles"])
    if "max_gap_h" in d: c["max_gap_h"] = clamp(d["max_gap_h"], 1, 720, 72)
    if "temperature" in d: c["upstream"]["temperature"] = clamp(d["temperature"], 0.0, 1.5, 0.8, float)
    if "max_tokens" in d: c["upstream"]["max_tokens"] = clamp(d["max_tokens"], 100, 4000, 2500)
    if "user_name" in d: c["user_name"] = str(d["user_name"])[:40] or "Собеседник"
    write_json(path, c, indent=2)

STUDIO_POST = {
    "memory": lambda d: studio_api.memory_edit(d["id"], d),
    "player_save": lambda d: studio_api.player_save(d),
    "player_delete": lambda d: studio_api.player_delete(d["id"]),
    "player_active": lambda d: studio_api.player_active(d["id"]),
    "chat_player": lambda d: studio_api.chat_set_player(d["id"], d["player"]),
    "feelings": lambda d: studio_api.chat_set_feelings(d["id"], d.get("vals") or {}),
    "chat_delete": lambda d: studio_api.chat_delete(d["id"]),
    "profile_save": lambda d: studio_api.profile_save(d),
    "char_generate": lambda d: studio_api.char_generate(d.get("idea", ""), d.get("opts") or {}),
    "char_save": lambda d: studio_api.char_save(d["id"], d),
    "char_core": lambda d: {"profile": studio_api.make_core_profile(d["id"])},
}

CHAT_POST = {
    "new": lambda d: CHAT.new_chat(d["char"], d.get("drop")),
    "send": lambda d: CHAT.send(d["id"], d.get("blocks")),
    "retry": lambda d: CHAT.retry(d["id"]),
    "swipe": lambda d: CHAT.swipe(d["id"]),
    "pick_alt": lambda d: CHAT.pick_alt(d["id"], int(d["n"])),
    "edit": lambda d: CHAT.edit(d["id"], int(d["idx"]), d.get("blocks")),
    "delete": lambda d: CHAT.delete(d["id"], int(d["idx"])),
    "delete_chat": lambda d: CHAT.delete_chat(d["id"]),
    "initiative": lambda d: CHAT.set_initiative(d["id"], d.get("on"), d.get("freq")),
    "seen": lambda d: CHAT.mark_seen(d["id"]),
}

INIT_EVERY_S = 300
def initiative_loop():
    """Every 5 minutes: does she text first in any texting chat (the core decides)? If so, a push to the phone."""
    time.sleep(60)
    while True:
        try:
            for ch, text in CHAT.initiative_tick(time.time()):
                try: PUSH.send_all(PUSH.payload(ch, text, CHAT.app_settings()["push_text"]))
                except Exception as e: print("push:", e)
        except Exception as e:
            print("initiative:", e)
        time.sleep(INIT_EVERY_S)

def app_settings_set(d):
    c = local_cfg()
    if "quiet" in d: c["quiet"] = [int(d["quiet"][0]) % 24, int(d["quiet"][1]) % 24]
    if "push_text" in d: c["push_text"] = bool(d["push_text"])
    write_json(LOCAL_CFG, c)
    return CHAT.app_settings()

def studio_get(path, q):
    g = lambda k: q.get(k, [""])[0]
    if path == "chats2": return studio_api.chats_list()
    if path == "story": return studio_api.chat_story(g("id"), [])
    if path == "turns": return studio_api.turns_raw(g("id"))
    if path == "memory": return studio_api.memory_get(g("id"))
    if path == "players": return studio_api.players_list()
    if path == "relations":
        import engine                             # core/ is on the path (studio_api.py)
        return engine.RELATIONS
    if path == "profiles2": return studio_api.profiles_list()
    if path == "chars": return studio_api.chars_list()
    if path == "char": return studio_api.char_get(g("id"))
    return None

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def from_this_pc(self):
        """A person at this PC. `tailscale serve` (and any reverse proxy) connects from 127.0.0.1 on behalf of the phone:
        its forwarding headers mark the request as remote."""
        if self.client_address[0] not in ("127.0.0.1", "::1"): return False
        host = (self.headers.get("Host") or "").lower()          # another name pointing at 127.0.0.1 = DNS rebinding
        if host.rsplit(":", 1)[0] not in ("127.0.0.1", "localhost", "[::1]"): return False
        return not any(k.lower().startswith(("x-forwarded-", "tailscale-", "forwarded")) for k in self.headers.keys())
    def cross_site(self):
        """A POST sent by some other site's page in this browser: its Origin is not the address Studio was opened at."""
        origin = self.headers.get("Origin")
        return bool(origin) and origin.lower() not in ("http://" + (self.headers.get("Host") or "").lower(),
                                                        "https://" + (self.headers.get("Host") or "").lower())
    def gate(self, path):
        """This PC, or a phone with the QR cookie. Otherwise 401 for the API and the «scan the QR» page for the rest."""
        if path == "/pair" or path == "/sw.js" or path.startswith("/pwa/"): return True
        if self.from_this_pc() or access.allowed(self.headers.get("Cookie")): return True
        if path.startswith("/api/"): self.send(401, {"error": "нужен вход: отсканируй QR в Studio → Телефон"})
        else: self.pair_page()
        return False
    def pair_page(self):
        self.send(200, open(os.path.join(ROOT, "pair.html"), "rb").read(), "text/html; charset=utf-8")
    def phone_link(self, base=""):
        """The QR link. `base` = the user's own address for the phone (https://….ts.net with tailscale serve)."""
        base = (base or "").strip().rstrip("/")
        if not re.fullmatch(r"https?://[A-Za-z0-9.\-\[\]:]+", base): base = f"http://{lan_ip() or '127.0.0.1'}:{PORT}"
        return {"url": f"{base}/pair?k={access.token()}", "lan": lan_ip(), "port": PORT}
    def send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, (dict, list)): body = json.dumps(body, ensure_ascii=False).encode()
        elif isinstance(body, str): body = body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body))); self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if not self.gate(path): return
        if path == "/pair":                         # the phone scanned the QR: remember it for a year
            k = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("k", [""])[0]
            if not access.valid(k): return self.pair_page()
            self.send_response(302); self.send_header("Location", "/#chat")
            self.send_header("Set-Cookie", access.pair_cookie(k)); self.send_header("Content-Length", "0")
            self.send_header("Cache-Control", "no-store"); self.end_headers(); return
        if path == "/api/studio/model":             # the key stays on this PC: the phone does not see or change it
            if not self.from_this_pc(): return self.send(403, {"error": "только с этого ПК"})
            return self.send(200, model_cfg.get())
        if path == "/api/studio/phone":             # the QR link carries the key: only for a person at this PC
            if not self.from_this_pc(): return self.send(403, {"error": "только с этого ПК"})
            base = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("base", [""])[0]
            return self.send(200, self.phone_link(base))
        if path in ("/", "/index.html"):
            return self.send(200, open(os.path.join(ROOT, "ui.html"), "rb").read(), "text/html; charset=utf-8")
        if path == "/sw.js" or path.startswith("/pwa/"):    # installable app (PWA): manifest, icons, service worker
            fn = "sw.js" if path == "/sw.js" else os.path.basename(path)
            fp = os.path.join(ROOT, "pwa", fn)
            ct = {".png": "image/png", ".webmanifest": "application/manifest+json", ".js": "text/javascript; charset=utf-8"}.get(os.path.splitext(fn)[1])
            if ct and os.path.exists(fp): return self.send(200, open(fp, "rb").read(), ct)
            return self.send(404, {"error": "not found"})
        if path in ("/studio.js", "/qr.js", "/chat.js"):
            return self.send(200, open(os.path.join(ROOT, path[1:]), "rb").read(), "text/javascript; charset=utf-8")
        if path == "/local.js":                     # optional personal additions (studio/local/, never in git)
            fp = os.path.join(ROOT, "local", "ext.js")
            return self.send(200, open(fp, "rb").read() if os.path.exists(fp) else b"", "text/javascript; charset=utf-8")
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if path == "/api/chat/list": return self.send(200, CHAT.list_chats())
        if path == "/api/app/settings": return self.send(200, CHAT.app_settings())
        if path == "/api/push/key":
            try: return self.send(200, {"key": PUSH.public_key()})
            except Exception as e: return self.send(500, {"error": f"уведомления недоступны: {e}"})
        if path == "/api/chat/get":
            try: return self.send(200, CHAT.get_chat(q.get("id", [""])[0]))
            except FileNotFoundError: return self.send(404, {"error": "нет такого чата"})
        if path.startswith("/api/studio/"):
            try:
                res = studio_get(path[len("/api/studio/"):], q)
                if res is not None: return self.send(200, res)
            except Exception as e:
                return self.send(500, {"error": f"{type(e).__name__}: {e}"})
        if path == "/api/status":
            return self.send(200, {"state": "idle", "version": VERSION, "memory_model": MEM_MODEL["state"]})
        if path == "/api/studio/status":
            return self.send(200, px_status())
        if path == "/api/studio/log":
            return self.send(200, list(PX["log"])[-200:])
        if path.startswith("/out/"):
            fn = os.path.basename(urllib.parse.unquote(path[5:]))
            fp = os.path.join(OUT, fn)
            if fn.lower().endswith(".png") and os.path.exists(fp):
                return self.send(200, open(fp, "rb").read(), "image/png")
        self.send(404, {"error": "not found"})

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        if self.cross_site(): return self.send(403, {"error": "запрос с чужого сайта"})
        if not self.gate(path): return
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if not isinstance(data, dict): raise ValueError
        except ValueError:
            return self.send(400, {"error": "тело запроса — не JSON-объект"})
        if path == "/api/app/settings": return self.send(200, app_settings_set(data))
        if path == "/api/push/subscribe":
            try: return self.send(200, PUSH.subscribe(data))
            except ValueError as e: return self.send(400, {"error": str(e)})
        if path == "/api/push/test":
            try: n = PUSH.send_all({"title": "Thymos", "body": "Уведомления работают", "url": "/#chat", "tag": "test"})
            except Exception as e: return self.send(500, {"error": str(e)})
            return self.send(200, {"sent": n})
        if path.startswith("/api/chat/") and path[len("/api/chat/"):] in CHAT_POST:
            try:
                return self.send(200, CHAT_POST[path[len("/api/chat/"):]](data))
            except FileNotFoundError:
                return self.send(404, {"error": "нет такого чата"})
            except Exception as e:
                return self.send(400 if isinstance(e, (ValueError, KeyError)) else 500, {"error": str(e) or type(e).__name__})
        if path.startswith("/api/studio/") and path[len("/api/studio/"):] in STUDIO_POST:
            try:
                return self.send(200, STUDIO_POST[path[len("/api/studio/"):]](data) or {"ok": True})
            except Exception as e:
                return self.send(500, {"error": f"{type(e).__name__}: {e}"})
        if path == "/api/studio/start":
            err = px_start()
            return self.send(409 if err else 200, {"error": err} if err else {"ok": True})
        if path == "/api/studio/stop":
            px_stop(); return self.send(200, {"ok": True})
        if path == "/api/studio/restart":
            px_stop(); time.sleep(0.5); err = px_start()
            return self.send(409 if err else 200, {"error": err} if err else {"ok": True})
        if path == "/api/studio/config":
            px_set_config(data); return self.send(200, {"ok": True})
        if path in ("/api/studio/model", "/api/studio/model/test"):
            if not self.from_this_pc(): return self.send(403, {"error": "только с этого ПК"})
            args = (str(data.get("provider") or ""), data.get("model"), data.get("key"), data.get("base_url"))
            if path.endswith("/test"): return self.send(200, model_cfg.test(*args))
            try: res = model_cfg.save(*args)
            except ValueError as e: return self.send(400, {"error": str(e)})
            px_stop(); err = px_start()                 # the core reads its config at start
            return self.send(200, dict(res, restart_error=err))
        if path == "/api/studio/phone/reset":       # every paired phone is out
            if not self.from_this_pc(): return self.send(403, {"error": "только с этого ПК"})
            access.reset(); return self.send(200, self.phone_link())
        if path == "/api/quit":                      # the shortcut runs Studio without a console: it is closed from the page
            self.send(200, {"ok": True})
            threading.Thread(target=lambda: (time.sleep(0.3), px_stop(), os._exit(0)), daemon=True).start(); return
        if path.startswith("/api/local/") and LOCAL_EXT:
            try: res = LOCAL_EXT.post(path[len("/api/local/"):], data, {"out": OUT, "cfg": local_cfg()})
            except Exception as e: return self.send(500, {"error": f"{type(e).__name__}: {e}"})
            if res is not None: return self.send(200, res)
        self.send(404, {"error": "not found"})

def _load_local_ext():
    """studio/local/ext.py: personal additions that stay out of the repo (studio/.gitignore has local/)."""
    fp = os.path.join(ROOT, "local", "ext.py")
    if not os.path.exists(fp): return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("studio_local_ext", fp)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod
MDNS = [None]                                       # mdns.Responder: "thymos.local" -> this PC's current IP
try: LOCAL_EXT = _load_local_ext()
except Exception as e: LOCAL_EXT = None; print("local ext:", e)

if __name__ == "__main__":
    print(f"Thymos {VERSION}: http://127.0.0.1:{PORT}   (Ctrl+C или закрыть окно — выключить)")
    if lan_ip(): print(f"Телефон в той же Wi-Fi: Studio → Телефон (QR), адрес http://{lan_ip()}:{PORT}")
    ThreadingHTTPServer.allow_reuse_address = False   # on Windows reuse lets a 2nd copy silently share the port
    try:
        srv = ThreadingHTTPServer((HOST, PORT), H)
    except OSError:
        print(f"Порт {PORT} уже занят: Thymos Studio уже запущена. Открой http://127.0.0.1:{PORT}")
        import webbrowser; webbrowser.open(f"http://127.0.0.1:{PORT}")
        raise SystemExit(1)
    if os.environ.get("ANIMA_PORT") is None:          # the real instance (not a test copy) brings the core up with it
        threading.Thread(target=lambda: print("Ядро:", px_start() or "запущено"), daemon=True).start()
        threading.Thread(target=memory_model_warm, daemon=True).start()
        if "--no-browser" not in sys.argv:
            import webbrowser; threading.Timer(1.0, lambda: webbrowser.open(f"http://127.0.0.1:{PORT}")).start()
        if HOST == "0.0.0.0":   # reachable from the phone: give it a stable name
            import mdns
            MDNS[0] = mdns.start(local_cfg().get("mdns_name", "thymos"))
    threading.Thread(target=initiative_loop, daemon=True).start()
    srv.serve_forever()