import os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "studio"))
import chat as C  # noqa: E402
import push  # noqa: E402

CHAT = {"id": "c1", "name": "Лина", "profile": "p", "char": "x", "texting": True}


class Payload(unittest.TestCase):
    def test_payload_hides_text(self):
        self.assertEqual(push.payload(CHAT, "скучаю", False), {"title": "Лина", "body": "новое сообщение", "url": "/#chat/c1", "tag": "c1"})

    def test_payload_shows_text(self):
        self.assertEqual(push.payload(CHAT, "скучаю", True)["body"], "скучаю")

    def test_payload_long_text_cut(self):
        self.assertLessEqual(len(push.payload(CHAT, "а" * 500, True)["body"]), 140)


class Tick(unittest.TestCase):
    def setUp(self):
        self.saved = (C.CHATS, C._initiate, C._is_texting, C._system, C.app_settings)
        C.CHATS = tempfile.mkdtemp()
        C._is_texting = lambda ch: ch.get("texting", False)
        C._system = lambda ch, recent: "SYS"
        C.app_settings = lambda: {"quiet": [23, 9]}
        self.asked = []

    def tearDown(self):
        C.CHATS, C._initiate, C._is_texting, C._system, C.app_settings = self.saved

    def make(self, cid, texting, on=True):
        ch = {"id": cid, "char": "x", "profile": "p", "player": "", "created": 0, "texting": texting, "name": "Лина",
              "initiative": {"on": on, "freq": "often"},
              "messages": [{"role": "her", "blocks": [{"k": "say", "t": "Привет."}], "t": 100.0},
                           {"role": "user", "blocks": [{"k": "say", "t": "Хай"}], "t": 200.0},
                           {"role": "her", "blocks": [{"k": "say", "t": "Пока."}], "t": 300.0}]}
        C._save(ch)

    def answer(self, text):
        def ini(body):
            self.asked.append(body); return {"text": text, "kind": "first" if text else None, "why": "тест"}
        C._initiate = ini

    def test_tick_skips_scene(self):
        self.make("s1", texting=False); self.answer("привет")
        self.assertEqual(C.initiative_tick(1000.0), [])
        self.assertEqual(self.asked, [])

    def test_tick_skips_off(self):
        self.make("t0", texting=True, on=False); self.answer("привет")
        self.assertEqual(C.initiative_tick(1000.0), [])

    def test_tick_appends_init(self):
        self.make("t1", texting=True); self.answer("скучаю\n\nты где?")
        got = C.initiative_tick(1000.0)
        self.assertEqual([c["id"] for c, _ in got], ["t1"])
        r = self.asked[0]["thymos"]["rules"]
        self.assertEqual((r["freq"], r["quiet"], r["last_player"], r["last_any"]), ("often", [23, 9], 200.0, 300.0))
        self.assertEqual(r["last_init"], 0)
        self.assertIn("hour", r); self.assertIn("day", r)
        ms = C.get_chat("t1")["messages"]
        self.assertEqual([(m["blocks"][0]["t"], m.get("init")) for m in ms[-2:]], [("скучаю", True), ("ты где?", True)])

    def test_tick_no_text_changes_nothing(self):
        self.make("t2", texting=True); self.answer(None)
        self.assertEqual(C.initiative_tick(1000.0), [])
        self.assertEqual(len(C.get_chat("t2")["messages"]), 3)

    def test_tick_skips_unanswered_player(self):
        self.make("t4", texting=True); self.answer("привет")
        ch = C.get_chat("t4"); ch["messages"].append({"role": "user", "blocks": [{"k": "say", "t": "ау"}], "t": 400.0, "error": "сеть"}); C._save(ch)
        self.assertEqual(C.initiative_tick(1000.0), [])
        self.assertEqual(self.asked, [])

    def test_tick_reports_live_init(self):
        self.make("t5", texting=True); self.answer(None)
        ch = C.get_chat("t5"); ch["messages"].append({"role": "her", "blocks": [{"k": "say", "t": "ты где?"}], "t": 500.0, "init": True}); C._save(ch)
        C.initiative_tick(1000.0)
        self.assertEqual(self.asked[0]["thymos"]["rules"]["last_init"], 500.0)


    def test_tick_during_send_loses_nothing(self):
        import threading
        self.make("t3", texting=True); self.answer("я тут")
        saved_core = C._core
        started, tick_done = threading.Event(), []
        def slow_core(body):
            started.set()
            th = threading.Thread(target=lambda: tick_done.append(C.initiative_tick(1000.0)))
            th.start(); th.join(0.3)                   # the poll tries to write while the turn is in flight
            return "ответ на ход"
        C._core = slow_core
        try:
            C.send("t3", [{"k": "say", "t": "ещё"}])
        finally:
            C._core = saved_core
        import time; time.sleep(0.3)
        texts = [m["blocks"][0]["t"] for m in C.get_chat("t3")["messages"]]
        self.assertIn("ещё", texts); self.assertIn("ответ на ход", texts); self.assertIn("я тут", texts)


if __name__ == "__main__":
    unittest.main()
