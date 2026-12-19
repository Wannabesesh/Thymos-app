import os, sys, tempfile, time, unittest
from unittest import mock
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
import proxy  # noqa: E402

CONV = [{"role": "assistant", "content": "Привет."}, {"role": "user", "content": "Привет!"}]


class ExplicitIds(unittest.TestCase):
    def test_explicit_chat_id(self):
        cid, c = proxy.resolve_chat({"thymos": {"chat": "abc"}}, CONV, {"id": "default"})
        self.assertEqual(cid, "app_abc")
        self.assertIsInstance(c, dict)

    def test_chat_id_without_field_is_old_behaviour(self):
        cid, _ = proxy.resolve_chat({}, CONV, {"id": "default"})
        self.assertTrue(cid.startswith("chat_"))

    def test_explicit_profile(self):
        pid = next(iter(proxy.load_profiles()))
        p = proxy.resolve_profile({"thymos": {"profile": pid}}, "какой-то чужой текст", CONV)
        self.assertEqual(p["id"], pid)


class TextingHasNoActions(unittest.TestCase):
    def test_messenger_no_action(self):
        out = proxy.render({"messenger_style": True, "show_actions": True}, {"action": "улыбается", "messages": ["привет"]})
        self.assertEqual(out, "привет")

    def test_scene_keeps_actions(self):
        out = proxy.render({"show_actions": True}, {"action": "", "messages": ["*кивает* да"]})
        self.assertIn("*кивает*", out)

    def test_messenger_prompt_asks_for_no_action(self):
        v = {"mode": "warm"}
        self.assertIn(proxy.P.MSG_ACT_OFF, proxy.messenger_format({"messenger_style": True, "show_actions": True}, v, []))


class Initiate(unittest.TestCase):
    """POST /thymos/initiate: the rules decide; when she writes, the voice runs under the core's verdict (speak)."""
    def setUp(self):
        import tempfile, copy
        self.tmp = tempfile.mkdtemp()
        self.saved = {k: getattr(proxy, k) for k in ("CHATS", "load_profiles", "speak", "her_day")}
        base = proxy.load_profiles()["default"]
        texting = copy.deepcopy(base); texting.update(id="texting_t", messenger_style=True, life=False)
        texting.setdefault("genome", {}).update(loneliness=0.9)
        scene = copy.deepcopy(base); scene.update(id="scene_t")
        proxy.CHATS = self.tmp
        proxy.load_profiles = lambda: {"texting_t": texting, "scene_t": scene}
        proxy.her_day = lambda *a, **k: ({}, None)
        self.spoke = []
        def fake_speak(t):
            self.spoke.append(t)
            return {"messages": ["привет, ты как?"]}, {}, [], 1, [], []
        proxy.speak = fake_speak

    def tearDown(self):
        for k, v in self.saved.items(): setattr(proxy, k, v)

    def req(self, profile, **rules):
        r = {"freq": "often", "quiet": [0, 0], "hour": 14.0, "day": "2026-12-17", "last_player": 0, "last_any": 0}
        r.update(rules)
        return {"messages": [{"role": "system", "content": "карточка"}, {"role": "assistant", "content": "Привет."}],
                "thymos": {"chat": "t1", "profile": profile, "rules": r}}

    def test_ended_game_stays_quiet(self):
        class Fire:
            def random(self): return 0.0
        c = proxy.load_chat("app_t1"); c["state"] = proxy.K.fresh_state(proxy.profile_start(proxy.load_profiles()["texting_t"]))
        c["state"]["ended"] = True; proxy.save_chat("app_t1", c)
        out = proxy.handle_initiate(self.req("texting_t"), rng=Fire())
        self.assertIsNone(out["text"]); self.assertEqual(self.spoke, [])

    def test_scene_does_not_speak(self):
        out = proxy.handle_initiate(self.req("scene_t"))
        self.assertIsNone(out["text"]); self.assertEqual(self.spoke, [])

    def test_texting_speaks_and_records(self):
        class Fire:                                # the chance always fires
            def random(self): return 0.0
        out = proxy.handle_initiate(self.req("texting_t"), rng=Fire())
        self.assertEqual((out["text"], out["kind"]), ("привет, ты как?", "first"))
        self.assertEqual(len(self.spoke), 1)
        head = proxy.P.INITIATE["first"].split("{")[0]
        self.assertTrue(any(m["content"].startswith(head) for m in self.spoke[0].msgs if m["role"] == "system"))
        c = proxy.load_chat("app_t1")
        self.assertEqual(c["initiative"]["count"], 1)

    def test_quiet_hours_do_not_speak(self):
        out = proxy.handle_initiate(self.req("texting_t", quiet=[13, 15]))
        self.assertIsNone(out["text"]); self.assertEqual(out["why"], "тихие часы")


class DiaryForAppGames(unittest.TestCase):
    def test_app_games_get_diary(self):             # 1.0 scanned only chat_* (external clients): app games never had one
        with tempfile.TemporaryDirectory() as d:
            for f in ("app_abc.json", "app_abc.log.jsonl", "chat_old.json"): open(os.path.join(d, f), "w").write("{}")
            now = time.time(); p = {"id": "gen_x", "bio": "карточка"}
            with mock.patch.object(proxy, "CHATS", d), \
                 mock.patch.object(proxy, "load_chat", return_value={"last_time": now - 3 * 3600}), \
                 mock.patch.object(proxy, "load_profiles", return_value={"gen_x": p}), \
                 mock.patch.object(proxy.DIARY, "log_rows", return_value=[{"profile": "gen_x"}]), \
                 mock.patch.object(proxy.DIARY, "due", return_value=True), \
                 mock.patch.object(proxy, "load_player", return_value={"name": "Макс"}), \
                 mock.patch.object(proxy.EV2M, "brief", return_value=""), \
                 mock.patch.object(proxy.MEM, "last_summary", return_value=""), \
                 mock.patch.object(proxy.DIARY, "write") as w:
                proxy.diary_once(now)
            self.assertEqual(sorted(c.args[0] for c in w.call_args_list), ["app_abc", "chat_old"])


if __name__ == "__main__":
    unittest.main()
