"""The core (127.0.0.1:5005) answers Studio only: a web page open in this PC's browser must not run turns on the key."""
import http.client, json, os, sys, threading, unittest
from unittest import mock
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
import proxy  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

TURN = json.dumps({"model": "thymos", "messages": [{"role": "user", "content": "привет"}]}).encode()


class CoreAccess(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        proxy.TOKEN = "test-token"
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), proxy.H)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown(); cls.srv.server_close()

    def req(self, path, method="GET", body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
        c.request(method, path, body=body, headers=headers or {})
        r = c.getresponse(); data = r.read(); c.close()
        return r, data

    def turn(self, headers):
        with mock.patch.object(proxy, "handle_turn", return_value=("ок", {})) as h:
            r, _ = self.req("/v1/chat/completions", "POST", TURN, headers)
        return r, h.called

    def test_no_cors(self):
        r, _ = self.req("/v1/models")
        self.assertIsNone(r.getheader("Access-Control-Allow-Origin"))
        r, _ = self.req("/v1/chat/completions", "OPTIONS")
        self.assertNotEqual(r.status, 204)

    def test_turn_without_token_refused(self):
        r, ran = self.turn({})
        self.assertEqual(r.status, 403); self.assertFalse(ran)

    def test_turn_with_wrong_token_refused(self):
        r, ran = self.turn({"X-Thymos-Key": "guess"})
        self.assertEqual(r.status, 403); self.assertFalse(ran)

    def test_foreign_host_refused_even_with_token(self):     # DNS rebinding
        r, ran = self.turn({"X-Thymos-Key": "test-token", "Host": "evil.example"})
        self.assertEqual(r.status, 403); self.assertFalse(ran)

    def test_studio_turn_runs(self):
        r, ran = self.turn({"X-Thymos-Key": "test-token"})
        self.assertEqual(r.status, 200); self.assertTrue(ran)

    def test_initiate_needs_token(self):
        with mock.patch.object(proxy, "handle_initiate", return_value={}) as h:
            r, _ = self.req("/thymos/initiate", "POST", b"{}")
        self.assertEqual(r.status, 403); self.assertFalse(h.called)

    def test_models_probe_open_locally(self):                 # Studio's «is the core up» probe carries no token
        r, _ = self.req("/v1/models")
        self.assertEqual(r.status, 200)
        r, _ = self.req("/v1/models", headers={"Host": "evil.example"})
        self.assertEqual(r.status, 403)

    def test_token_file_written_and_read(self):
        d = os.path.join(ROOT, "tests", "_tok_tmp"); os.makedirs(d, exist_ok=True)
        try:
            t = proxy.new_token(d)
            import shared
            self.assertEqual(shared.core_token(d), t)
            self.assertGreaterEqual(len(t), 32)
        finally:
            for f in os.listdir(d): os.remove(os.path.join(d, f))
            os.rmdir(d)


if __name__ == "__main__":
    unittest.main()
