"""Every Studio route answers: no NameError hiding behind a route no unit test calls (1.0 shipped two such)."""
import glob, http.client, json, os, shutil, sys, tempfile, threading, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TMP = tempfile.mkdtemp(prefix="thymos-smoke-")
CORE = os.path.join(TMP, "core")                    # a throwaway core folder: routes that write config write here
os.makedirs(os.path.join(CORE, "profiles"))
for f in glob.glob(os.path.join(ROOT, "core", "*.py")) + glob.glob(os.path.join(ROOT, "core", "*.json")):
    if os.path.basename(f) != "config.json": shutil.copy(f, CORE)
for f in glob.glob(os.path.join(ROOT, "core", "profiles", "default.json")) + glob.glob(os.path.join(ROOT, "core", "profiles", "gen_starter_*.json")):
    shutil.copy(f, os.path.join(CORE, "profiles"))
shutil.copy(os.path.join(CORE, "config.example.json"), os.path.join(CORE, "config.json"))
os.environ["THYMOS_CORE"] = CORE
os.environ.setdefault("ANIMA_PORT", "0")            # a test copy: ui.py starts no core and no browser
sys.path.insert(0, os.path.join(ROOT, "studio"))
import access  # noqa: E402
import ui  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

GETS = ["/", "/studio.js", "/chat.js", "/qr.js", "/local.js", "/sw.js", "/pwa/manifest.webmanifest",
        "/api/status", "/api/chat/list", "/api/app/settings", "/api/studio/status", "/api/studio/log",
        "/api/studio/model", "/api/studio/phone", "/api/studio/chats2", "/api/studio/players", "/api/studio/relations",
        "/api/studio/profiles2", "/api/studio/chars", "/api/studio/char?id=starter_iya"]


class Smoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        access.PATH = os.path.join(TMP, "access.json")
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), ui.H)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); shutil.rmtree(TMP, ignore_errors=True)

    def req(self, path, method="GET", body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=20)
        c.request(method, path, body=body)
        r = c.getresponse(); data = r.read(); c.close()
        return r.status, data

    def test_every_get_route_answers(self):
        for path in GETS:
            with self.subTest(path=path):
                code, _ = self.req(path)          # a NameError inside a route drops the connection: req() raises
                self.assertEqual(code, 200)

    def test_status_reports_key_state(self):
        code, data = self.req("/api/studio/status")
        self.assertEqual(code, 200)
        self.assertIn("key_ok", json.loads(data))

    def test_core_settings_are_saved(self):
        code, _ = self.req("/api/studio/config", "POST", json.dumps({"temperature": 0.5, "max_tokens": 99999}).encode())
        self.assertEqual(code, 200)
        c = json.load(open(os.path.join(CORE, "config.json"), encoding="utf-8"))
        self.assertEqual(c["upstream"]["temperature"], 0.5)
        self.assertEqual(c["upstream"]["max_tokens"], 4000)          # clamped

    def test_malformed_body_is_400(self):
        code, data = self.req("/api/chat/delete_chat", "POST", b"{not json")
        self.assertEqual(code, 400)


if __name__ == "__main__":
    unittest.main()
