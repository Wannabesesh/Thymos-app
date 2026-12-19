import io, json, os, sys, unittest, urllib.error
from unittest import mock
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
import shared  # noqa: E402

OK = json.dumps({"choices": [{"message": {"content": '{"ok": true}'}, "finish_reason": "stop"}]}).encode()


class Resp(io.BytesIO):
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): self.close()


def http_400(msg):
    body = json.dumps({"error": {"message": msg}}).encode()
    return urllib.error.HTTPError("http://x/chat/completions", 400, "Bad Request", {}, io.BytesIO(body))


class AdaptBody(unittest.TestCase):
    BODY = {"thinking": {"type": "disabled"}, "x": 1}

    def test_deepseek_keeps_thinking(self):
        self.assertIn("thinking", shared.adapt_body({"provider": "deepseek"}, self.BODY))

    def test_openai_drops_thinking(self):
        out = shared.adapt_body({"provider": "openai"}, self.BODY)
        self.assertNotIn("thinking", out)
        self.assertEqual(out["x"], 1)
        self.assertIn("thinking", self.BODY)                  # the caller's body is not changed

    def test_no_provider_is_deepseek(self):
        self.assertEqual(shared.provider_of({})["base_url"], "https://api.deepseek.com")

    def test_unknown_provider_is_custom(self):
        self.assertEqual(shared.provider_of({"provider": "nope"})["id"], "custom")


class Retry(unittest.TestCase):
    def setUp(self):
        shared.DROPPED.clear()

    def test_retry_drops_rejected_param(self):
        sent = []
        def fake(req, timeout=None):
            sent.append(json.loads(req.data))
            if len(sent) == 1: raise http_400("Unrecognized request argument supplied: temperature")
            return Resp(OK)
        up = {"provider": "openai", "base_url": "http://retry.test/v1", "key_var": "T_KEY"}
        with mock.patch.dict(os.environ, {"T_KEY": "k"}), mock.patch("urllib.request.urlopen", fake):
            out = shared.chat_completion(up, {"model": "m", "temperature": 0.5, "messages": []}, 5)
        self.assertEqual(len(sent), 2)
        self.assertNotIn("temperature", sent[1])
        self.assertEqual(out["choices"][0]["message"]["content"], '{"ok": true}')

    def test_max_tokens_renamed(self):
        sent = []
        def fake(req, timeout=None):
            sent.append(json.loads(req.data))
            if len(sent) == 1: raise http_400("Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens' instead.")
            return Resp(OK)
        up = {"provider": "openai", "base_url": "http://rename.test/v1", "key_var": "T_KEY"}
        with mock.patch.dict(os.environ, {"T_KEY": "k"}), mock.patch("urllib.request.urlopen", fake):
            shared.chat_completion(up, {"model": "m", "max_tokens": 99, "messages": []}, 5)
            shared.chat_completion(up, {"model": "m", "max_tokens": 77, "messages": []}, 5)   # remembered: no 400 again
        self.assertEqual(len(sent), 3)
        self.assertEqual(sent[1].get("max_completion_tokens"), 99)
        self.assertNotIn("max_tokens", sent[2])
        self.assertEqual(sent[2].get("max_completion_tokens"), 77)

    def test_retry_drops_each_rejected_param(self):      # OpenAI reasoning models reject max_tokens, then temperature
        sent = []
        def fake(req, timeout=None):
            b = json.loads(req.data); sent.append(b)
            if "max_tokens" in b: raise http_400("Unsupported parameter: 'max_tokens'. Use 'max_completion_tokens' instead.")
            if "temperature" in b: raise http_400("Unsupported value: 'temperature' does not support 0.5 with this model.")
            return Resp(OK)
        up = {"provider": "openai", "base_url": "http://two.test/v1", "key_var": "T_KEY"}
        with mock.patch.dict(os.environ, {"T_KEY": "k"}), mock.patch("urllib.request.urlopen", fake):
            out = shared.chat_completion(up, {"model": "m", "max_tokens": 9, "temperature": 0.5, "messages": []}, 5)
        self.assertEqual(out["choices"][0]["message"]["content"], '{"ok": true}')
        self.assertEqual(len(sent), 3)

    def http(self, code, headers=None):
        return urllib.error.HTTPError("http://x/chat/completions", code, "err", headers or {}, io.BytesIO(b'{"error":"busy"}'))

    def test_busy_provider_is_retried(self):              # 429 / 5xx / dropped connection: wait and go again
        for first in (self.http(429, {"Retry-After": "1"}), self.http(503), urllib.error.URLError(ConnectionResetError())):
            with self.subTest(first=str(first)):
                calls = []
                def fake(req, timeout=None):
                    calls.append(1)
                    if len(calls) == 1: raise first
                    return Resp(OK)
                up = {"provider": "openai", "base_url": "http://busy.test/v1", "key_var": "T_KEY"}
                with mock.patch.dict(os.environ, {"T_KEY": "k"}), mock.patch("urllib.request.urlopen", fake), \
                     mock.patch.object(shared.time, "sleep") as sl:
                    out = shared.chat_completion(up, {"model": "m", "messages": []}, 5)
                self.assertEqual(len(calls), 2)
                self.assertTrue(sl.called)
                self.assertEqual(out["choices"][0]["message"]["content"], '{"ok": true}')

    def test_rate_limit_gives_up_with_plain_words(self):
        calls = []
        def fake(req, timeout=None): calls.append(1); raise self.http(429)
        up = {"provider": "openai", "base_url": "http://busy2.test/v1", "key_var": "T_KEY"}
        with mock.patch.dict(os.environ, {"T_KEY": "k"}), mock.patch("urllib.request.urlopen", fake), \
             mock.patch.object(shared.time, "sleep"):
            with self.assertRaises(RuntimeError) as cm:
                shared.chat_completion(up, {"model": "m", "messages": []}, 5)
        self.assertEqual(len(calls), 3)
        self.assertIn("лимит", str(cm.exception))

    def test_auth_error_not_retried(self):
        calls = []
        def fake(req, timeout=None): calls.append(1); raise self.http(401)
        up = {"provider": "openai", "base_url": "http://auth.test/v1", "key_var": "T_KEY"}
        with mock.patch.dict(os.environ, {"T_KEY": "k"}), mock.patch("urllib.request.urlopen", fake), \
             mock.patch.object(shared.time, "sleep"):
            with self.assertRaises(urllib.error.HTTPError):
                shared.chat_completion(up, {"model": "m", "messages": []}, 5)
        self.assertEqual(len(calls), 1)

    def test_other_400_is_raised(self):
        def fake(req, timeout=None): raise http_400("Invalid API key")
        up = {"provider": "openai", "base_url": "http://bad.test/v1", "key_var": "T_KEY"}
        with mock.patch.dict(os.environ, {"T_KEY": "k"}), mock.patch("urllib.request.urlopen", fake):
            with self.assertRaises(urllib.error.HTTPError):
                shared.chat_completion(up, {"model": "m", "messages": []}, 5)


class Keys(unittest.TestCase):
    def test_key_ready(self):                            # Studio's «key_ok»: Ollama is ready without a key
        self.assertTrue(shared.key_ready({"provider": "ollama", "base_url": "http://127.0.0.1:11434/v1", "key_var": "X"}))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("NOPE_KEY", None)
            self.assertFalse(shared.key_ready({"provider": "openai", "base_url": "u", "key_var": "NOPE_KEY", "key_file": "no_such_file"}))

    def test_ollama_needs_no_key(self):
        self.assertEqual(shared.api_key({"provider": "ollama", "key_var": "X_NO_SUCH_KEY_VAR"}), "")


class CoreBind(unittest.TestCase):
    def test_core_listens_on_localhost_only(self):
        import proxy                                      # a config "host": "0.0.0.0" must not open the core to the network
        self.assertEqual(proxy.bind_addr({"host": "0.0.0.0", "port": 5005}), ("127.0.0.1", 5005))


if __name__ == "__main__":
    unittest.main()
