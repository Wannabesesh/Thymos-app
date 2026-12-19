import http.client, json, os, sys, tempfile, threading, unittest
from unittest import mock
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "studio"))
sys.path.insert(0, os.path.join(ROOT, "core"))
os.environ.setdefault("ANIMA_PORT", "0")          # a test copy: ui.py does not start the core or a browser
import access  # noqa: E402
import ui  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

REMOTE = {"X-Forwarded-For": "192.168.1.50"}     # what a reverse proxy (tailscale serve) adds for the phone


class Gate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        access.PATH = os.path.join(cls.tmp.name, "access.json")
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), ui.H)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close(); cls.tmp.cleanup()

    def req(self, path, headers=None, method="GET", body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse(); data = r.read(); c.close()
        return r, data

    def test_local_needs_no_cookie(self):
        r, _ = self.req("/api/chat/list")
        self.assertEqual(r.status, 200)

    def test_forwarded_header_is_remote(self):
        r, _ = self.req("/api/chat/list", REMOTE)
        self.assertEqual(r.status, 401)

    def test_remote_page_is_pair_page(self):
        r, data = self.req("/", REMOTE)
        self.assertEqual(r.status, 200)
        self.assertIn("QR".encode(), data)
        self.assertNotIn(b"/chat.js", data)               # not the app itself

    def test_pair_sets_cookie(self):
        tok = access.token()
        r, _ = self.req("/pair?k=" + tok, REMOTE)
        self.assertEqual(r.status, 302)
        self.assertEqual(r.getheader("Location"), "/#chat")
        self.assertIn("thymos_access=" + tok, r.getheader("Set-Cookie"))
        r, _ = self.req("/api/chat/list", dict(REMOTE, Cookie="thymos_access=" + tok))
        self.assertEqual(r.status, 200)

    def test_bad_pair_rejected(self):
        r, data = self.req("/pair?k=wrong", REMOTE)
        self.assertEqual(r.status, 200)
        self.assertIsNone(r.getheader("Set-Cookie"))
        self.assertIn(b"QR", data)

    def test_reset_invalidates_cookie(self):
        old = access.token()
        access.reset()
        r, _ = self.req("/api/chat/list", dict(REMOTE, Cookie="thymos_access=" + old))
        self.assertEqual(r.status, 401)

    def test_phone_url_only_local(self):
        tok = access.token()
        r, _ = self.req("/api/studio/phone", dict(REMOTE, Cookie="thymos_access=" + tok))
        self.assertEqual(r.status, 403)
        r, data = self.req("/api/studio/phone")
        self.assertEqual(r.status, 200)
        self.assertTrue(json.loads(data)["url"].endswith("/pair?k=" + access.token()))

    def test_phone_reset_gives_new_link(self):
        before = access.token()
        r, data = self.req("/api/studio/phone/reset", method="POST", body=b"{}")
        self.assertEqual(r.status, 200)
        self.assertNotEqual(access.token(), before)
        self.assertIn(access.token(), json.loads(data)["url"])

    def test_remote_post_blocked(self):
        r, _ = self.req("/api/chat/send", REMOTE, method="POST", body=b'{"id": "x"}')
        self.assertEqual(r.status, 401)

    def test_model_screen_only_local(self):
        tok = access.token()
        for method, path in (("GET", "/api/studio/model"), ("POST", "/api/studio/model"), ("POST", "/api/studio/model/test")):
            r, _ = self.req(path, dict(REMOTE, Cookie="thymos_access=" + tok), method=method, body=b"{}" if method == "POST" else None)
            self.assertEqual(r.status, 403, path)

    def test_model_get_hides_key(self):
        r, data = self.req("/api/studio/model")
        self.assertEqual(r.status, 200)
        d = json.loads(data)
        self.assertIn("providers", d)
        self.assertNotIn("key", {k for k in d if k != "key_hint"})

    def test_model_save_restarts_core(self):
        import model_cfg
        calls = []
        with mock.patch.object(model_cfg, "save", lambda *a: calls.append(a) or {"provider": a[0]}), \
             mock.patch.object(ui, "px_stop", lambda: calls.append("stop")), mock.patch.object(ui, "px_start", lambda: calls.append("start")):
            r, data = self.req("/api/studio/model", method="POST",
                               body=json.dumps({"provider": "openai", "model": "m", "key": "k"}).encode())
        self.assertEqual(r.status, 200)
        self.assertEqual(calls, [("openai", "m", "k", None), "stop", "start"])

    def test_model_save_error_is_400(self):
        r, data = self.req("/api/studio/model", method="POST", body=json.dumps({"provider": "custom", "model": "m"}).encode())
        self.assertEqual(r.status, 400)
        self.assertIn("URL", json.loads(data)["error"])

    def test_status_has_version_and_memory_model(self):
        r, data = self.req("/api/status")
        d = json.loads(data)
        self.assertEqual(d["version"], open(os.path.join(ROOT, "VERSION")).read().strip())
        self.assertIn(d["memory_model"], ("ready", "loading", "error", "missing"))

    def test_status_open_to_phone(self):                 # the pair page itself needs nothing, but a paired phone polls it
        r, _ = self.req("/api/status", dict(REMOTE, Cookie="thymos_access=" + access.token()))
        self.assertEqual(r.status, 200)

    def test_chat_and_studio_post_routes_reach_handlers(self):   # a slicing slip once sent every /api/chat/* POST to 404
        for path, body in (("/api/chat/delete_chat", {"id": "no_such_game"}), ("/api/studio/chat_delete", {"id": "no_such_game"})):
            r, data = self.req(path, method="POST", body=json.dumps(body).encode())
            self.assertNotEqual(json.loads(data or b"{}").get("error"), "not found", path)

    def test_cross_site_post_refused(self):              # a web page open on this PC must not drive Studio (CSRF)
        r, _ = self.req("/api/chat/delete_chat", {"Origin": "http://evil.example", "Content-Type": "text/plain"},
                        method="POST", body=b'{"id": "no_such_game"}')
        self.assertEqual(r.status, 403)

    def test_own_origin_post_allowed(self):
        port = self.srv.server_address[1]
        for origin in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
            r, _ = self.req("/api/chat/delete_chat", {"Origin": origin, "Host": origin[7:]}, method="POST", body=b'{"id": "x"}')
            self.assertEqual(r.status, 200, origin)

    def test_foreign_host_is_not_local(self):            # DNS rebinding: evil.example resolving to 127.0.0.1
        r, data = self.req("/api/studio/phone", {"Host": "evil.example"})
        self.assertNotEqual(r.status, 200)
        self.assertNotIn(b"pair?k=", data)

    def test_phone_link_for_own_https_address(self):     # tailscale serve: the QR must carry the ts.net address
        r, data = self.req("/api/studio/phone?base=https://pc.tail1234.ts.net/")
        self.assertTrue(json.loads(data)["url"].startswith("https://pc.tail1234.ts.net/pair?k="))
        r, data = self.req("/api/studio/phone?base=javascript:alert(1)")
        self.assertTrue(json.loads(data)["url"].startswith("http://"))

    def test_static_files_served(self):                   # a rename once broke /studio.js with green tests
        for path in ("/studio.js", "/chat.js", "/qr.js"):
            r, _ = self.req(path)
            self.assertEqual(r.status, 200, path)


class MemoryModel(unittest.TestCase):
    def test_ready_only_with_onnx_file(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(ui.memory_model_cached(d))
            sub = os.path.join(d, "models--Qdrant--multilingual-e5-large-onnx", "snapshots", "x")
            os.makedirs(sub)
            self.assertFalse(ui.memory_model_cached(d))               # an interrupted download: folder without the model
            open(os.path.join(sub, "model.onnx"), "wb").write(b"0")
            self.assertTrue(ui.memory_model_cached(d))


class Token(unittest.TestCase):
    def test_cookie_header_parsing(self):
        with tempfile.TemporaryDirectory() as d:
            access.PATH = os.path.join(d, "access.json")
            tok = access.token()
            self.assertEqual(len(tok), 43)                    # 32 bytes, urlsafe base64
            self.assertTrue(access.allowed("a=1; thymos_access=" + tok + "; b=2"))
            self.assertFalse(access.allowed(None))
            self.assertFalse(access.allowed("thymos_access="))
            self.assertFalse(access.allowed("thymos_access=" + tok[:-1]))
            self.assertIn("HttpOnly", access.pair_cookie(tok))
            self.assertIn("Max-Age=31536000", access.pair_cookie(tok))


if __name__ == "__main__":
    unittest.main()
