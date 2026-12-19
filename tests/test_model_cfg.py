import json, os, sys, tempfile, unittest
from unittest import mock
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "studio"))
sys.path.insert(0, os.path.join(ROOT, "core"))
import model_cfg as M  # noqa: E402

CLEAN_ENV = {k: v for k, v in os.environ.items() if not k.endswith("_API_KEY")}


class ModelCfg(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        M.CONFIG = os.path.join(d, "config.json")
        M.ENV = os.path.join(d, ".env")
        json.dump({"port": 5005, "user_name": "Игрок", "upstream": {"base_url": "https://api.deepseek.com", "model": "deepseek-flash",
                   "key_var": "DEEPSEEK_API_KEY", "key_file": "../.env", "temperature": 0.8, "max_tokens": 2500}},
                  open(M.CONFIG, "w", encoding="utf-8"))
        open(M.ENV, "w", encoding="utf-8").write("XAI_API_KEY=a\n")
        self.env = mock.patch.dict(os.environ, CLEAN_ENV, clear=True); self.env.start()

    def tearDown(self):
        self.env.stop(); self.tmp.cleanup()

    def cfg(self): return json.load(open(M.CONFIG, encoding="utf-8"))
    def env_lines(self): return open(M.ENV, encoding="utf-8").read().split()

    def test_save_keeps_other_env_lines(self):
        M.save("openai", "gpt-x", "sk-1", None)
        self.assertIn("XAI_API_KEY=a", self.env_lines())
        self.assertIn("OPENAI_API_KEY=sk-1", self.env_lines())
        up = self.cfg()["upstream"]
        self.assertEqual(up["provider"], "openai")
        self.assertEqual(up["base_url"], "https://api.openai.com/v1")
        self.assertEqual(up["model"], "gpt-x")
        self.assertEqual(up["key_var"], "OPENAI_API_KEY")
        self.assertEqual(up["temperature"], 0.8)                 # other upstream keys kept
        self.assertEqual(self.cfg()["user_name"], "Игрок")       # and the rest of the config

    def test_empty_key_keeps_existing(self):
        M.save("openai", "gpt-x", "sk-1", None)
        M.save("openai", "gpt-y", "", None)
        self.assertIn("OPENAI_API_KEY=sk-1", self.env_lines())
        self.assertEqual(self.env_lines().count("OPENAI_API_KEY=sk-1"), 1)

    def test_new_key_replaces_old_line(self):
        M.save("openai", "gpt-x", "sk-1", None)
        M.save("openai", "gpt-x", "sk-2", None)
        self.assertNotIn("OPENAI_API_KEY=sk-1", self.env_lines())
        self.assertIn("OPENAI_API_KEY=sk-2", self.env_lines())

    def test_key_hint_masks(self):
        M.save("openai", "gpt-x", "sk-secret-abcd", None)
        g = M.get()
        self.assertTrue(g["has_key"])
        self.assertTrue(g["key_hint"].endswith("abcd"))
        self.assertNotIn("secret", g["key_hint"])
        self.assertNotIn("sk-secret-abcd", json.dumps(g))

    def test_custom_needs_url(self):
        with self.assertRaises(ValueError):
            M.save("custom", "m", "k", None)

    def test_custom_url_saved(self):
        M.save("custom", "m", "k", "http://my.host:8000/v1/")
        self.assertEqual(self.cfg()["upstream"]["base_url"], "http://my.host:8000/v1")

    def test_unknown_provider_rejected(self):
        with self.assertRaises(ValueError):
            M.save("nope", "m", "k", None)

    def test_empty_model_is_provider_default(self):
        M.save("xai", "", "k", None)
        self.assertEqual(self.cfg()["upstream"]["model"], M.PROVIDERS["xai"]["model"])

    def test_status_reports_missing_key(self):
        open(M.ENV, "w").close()
        self.assertFalse(M.get()["has_key"])
        self.assertEqual(M.get()["key_hint"], "")

    def test_ollama_needs_no_key(self):
        M.save("ollama", "qwen3.5:4b", None, None)
        self.assertTrue(M.get()["has_key"])

    @unittest.skipUnless(os.name == "posix", "file modes are a Unix thing")
    def test_env_readable_only_by_owner(self):
        M.save("openai", "gpt-x", "sk-1", None)
        self.assertEqual(os.stat(M.ENV).st_mode & 0o777, 0o600)

    def test_key_with_newline_rejected(self):              # one line per key in .env: no injecting a second variable
        with self.assertRaises(ValueError):
            M.save("openai", "gpt-x", "sk-1\nXAI_API_KEY=evil", None)

    def test_get_lists_providers(self):
        ids = [p["id"] for p in M.get()["providers"]]
        self.assertEqual(ids[0], "deepseek")
        self.assertIn("custom", ids)
        self.assertEqual(M.get()["provider"], "deepseek")        # no "provider" in the config = DeepSeek

    def test_check_reports_provider_error(self):
        import io, urllib.error
        err = urllib.error.HTTPError("u", 401, "Unauthorized", {}, io.BytesIO(b'{"error":{"message":"Incorrect API key provided"}}'))
        with mock.patch("shared.chat_completion", side_effect=err):
            r = M.test("openai", "gpt-x", "sk-bad", None)
        self.assertFalse(r["ok"])
        self.assertIn("Incorrect API key", r["error"])

    def test_check_uses_given_key_and_cleans_up(self):
        seen = {}
        def fake(up, body, timeout):
            seen["key"] = os.environ.get(up["key_var"]); seen["var"] = up["key_var"]
            return {"choices": [{"message": {"content": '{"ok": true}'}}]}
        with mock.patch("shared.chat_completion", fake):
            r = M.test("openai", "gpt-x", "sk-try", None)
        self.assertTrue(r["ok"])
        self.assertEqual(seen["key"], "sk-try")
        self.assertNotIn(seen["var"], os.environ)

    def test_check_without_key(self):
        self.assertEqual(M.test("openai", "gpt-x", "", None), {"ok": False, "error": "нет ключа"})


if __name__ == "__main__":
    unittest.main()
