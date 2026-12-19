import os, sys, tempfile, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "studio"))
import chat as C  # noqa: E402

ACT, SAY = "act", "say"


class Blocks(unittest.TestCase):
    def test_blocks_roundtrip(self):
        b = [{"k": ACT, "t": "Сажусь рядом"}, {"k": SAY, "t": "Значит, повезло мне."}, {"k": ACT, "t": "Киваю бармену"}]
        txt = C.blocks_to_text(b)
        self.assertEqual(txt, "*Сажусь рядом*\n\nЗначит, повезло мне.\n\n*Киваю бармену*")
        self.assertEqual(C.text_to_blocks(txt), b)

    def test_text_to_blocks_inline_action(self):
        self.assertEqual(C.text_to_blocks("*кивает* «Да.» *улыбается*"),
                         [{"k": ACT, "t": "кивает"}, {"k": SAY, "t": "«Да.»"}, {"k": ACT, "t": "улыбается"}])

    def test_text_to_blocks_unbalanced(self):
        self.assertEqual(C.text_to_blocks("*кивает да"), [{"k": SAY, "t": "*кивает да"}])

    def test_empty_blocks_dropped(self):
        self.assertEqual(C.blocks_to_text([{"k": ACT, "t": "  "}, {"k": SAY, "t": "привет"}]), "привет")


class SystemText(unittest.TestCase):
    CHAR = {"name": "Лина", "description": "барменша", "personality": "колкая", "scenario": "бар",
            "preset": {"main": "Пиши от лица Лины."},
            "lorebook": [{"name": "бар", "keys": ["бар"], "content": "Бар «Сыч» открыт до трёх."},
                         {"name": "море", "keys": ["море"], "content": "Она выросла у моря."}]}

    def test_lorebook_match(self):
        s = C.system_text(self.CHAR, {"name": "Макс", "about": "высокий"}, ["Пошли в БАР?"])
        self.assertIn("Бар «Сыч» открыт до трёх.", s)
        self.assertNotIn("Она выросла у моря.", s)
        for part in ("Пиши от лица Лины.", "барменша", "Макс", "высокий"):
            self.assertIn(part, s)


class Sending(unittest.TestCase):
    def setUp(self):
        self.saved = (C.CHATS, C._core, C._is_texting, C._system)
        C.CHATS = tempfile.mkdtemp()
        self.sent = []
        C._is_texting = lambda chat: chat.get("_texting", False)
        C._system = lambda chat, recent: "SYS"

    def tearDown(self):
        C.CHATS, C._core, C._is_texting, C._system = self.saved

    def make(self, msgs, texting=False):
        ch = {"id": "c1", "char": "x", "profile": "p", "player": "", "created": 0, "messages": msgs,
              "initiative": {"on": False, "freq": "sometimes"}, "_texting": texting}
        C._save(ch); return ch

    def reply(self, text):
        def core(body):
            self.sent.append(body); return text
        C._core = core

    def test_send_puts_ids_and_history(self):
        self.make([{"role": "her", "blocks": [{"k": SAY, "t": "Привет."}], "t": 1}])
        self.reply("*улыбается* Ну привет.")
        ch = C.send("c1", [{"k": SAY, "t": "Хай"}])
        body = self.sent[0]
        self.assertEqual(body["thymos"], {"chat": "c1", "profile": "p"})
        self.assertEqual([m["role"] for m in body["messages"]], ["system", "assistant", "user"])
        self.assertEqual(body["messages"][2]["content"], "Хай")
        self.assertEqual(ch["messages"][-1]["blocks"], [{"k": ACT, "t": "улыбается"}, {"k": SAY, "t": "Ну привет."}])

    def test_send_failure_keeps_player_message(self):
        self.make([{"role": "her", "blocks": [{"k": SAY, "t": "Привет."}], "t": 1}])
        def boom(body): raise OSError("нет связи с ядром")
        C._core = boom
        ch = C.send("c1", [{"k": SAY, "t": "Хай"}])
        self.assertEqual(ch["messages"][-1]["role"], "user")
        self.assertIn("нет связи", ch["messages"][-1]["error"])
        self.assertEqual(len(C.get_chat("c1")["messages"]), 2)       # saved, not lost
        self.reply("Ага.")                                            # «повторить»
        ch = C.retry("c1")
        self.assertIsNone(ch["messages"][-2].get("error"))
        self.assertEqual(ch["messages"][-1]["blocks"], [{"k": SAY, "t": "Ага."}])

    def test_resend_of_answered_turn_is_not_doubled(self):
        # the phone froze the app while she was typing: the reply was saved, the screen never showed it, he sent again
        self.make([{"role": "her", "blocks": [{"k": SAY, "t": "Привет."}], "t": 1}])
        self.reply("Ага.")
        C.send("c1", [{"k": SAY, "t": "Хай"}])
        ch = C.send("c1", [{"k": SAY, "t": " Хай "}])
        self.assertEqual(len(self.sent), 1)
        self.assertEqual([m["role"] for m in ch["messages"]], ["her", "user", "her"])

    def test_same_words_later_are_a_new_turn(self):
        self.make([{"role": "her", "blocks": [{"k": SAY, "t": "Привет."}], "t": 1}])
        self.reply("Ага.")
        C.send("c1", [{"k": SAY, "t": "Хай"}])
        ch = C.get_chat("c1"); ch["messages"][-1]["t"] -= 600; C._save(ch)
        ch = C.send("c1", [{"k": SAY, "t": "Хай"}])
        self.assertEqual(len(self.sent), 2)

    def test_swipe_targets_last_reply(self):
        self.make([{"role": "her", "blocks": [{"k": SAY, "t": "Привет."}], "t": 1},
                   {"role": "user", "blocks": [{"k": SAY, "t": "Хай"}], "t": 2},
                   {"role": "her", "blocks": [{"k": SAY, "t": "Ну?"}], "t": 3, "init": True}])
        self.reply("Другой ответ.")
        ch = C.swipe("c1")
        self.assertEqual(self.sent[0]["messages"][-1], {"role": "user", "content": "Хай"})
        self.assertEqual([m["blocks"][0]["t"] for m in ch["messages"]], ["Привет.", "Хай", "Другой ответ."])
        self.assertEqual(ch["messages"][-1]["alts"], ["Ну?"])

    def test_pick_alt_swaps_back(self):
        self.make([{"role": "user", "blocks": [{"k": SAY, "t": "Хай"}], "t": 2},
                   {"role": "her", "blocks": [{"k": "act", "t": "кивает"}, {"k": SAY, "t": "Ну?"}], "t": 3}])
        self.reply("Другой ответ.")
        C.swipe("c1")
        ch = C.pick_alt("c1", 0)
        self.assertEqual(ch["messages"][-1]["blocks"], [{"k": "act", "t": "кивает"}, {"k": SAY, "t": "Ну?"}])
        self.assertEqual(ch["messages"][-1]["alts"], ["Другой ответ."])
        self.assertEqual(len(self.sent), 1)              # no core call for an old variant

    def test_failed_swipe_keeps_reply(self):
        self.make([{"role": "user", "blocks": [{"k": SAY, "t": "Хай"}], "t": 2},
                   {"role": "her", "blocks": [{"k": SAY, "t": "Ну?"}], "t": 3}])
        def boom(body): raise RuntimeError("нет денег")
        C._core = boom
        with self.assertRaises(RuntimeError): C.swipe("c1")
        ms = C.get_chat("c1")["messages"]
        self.assertEqual([m["blocks"][0]["t"] for m in ms], ["Хай", "Ну?"])
        self.assertNotIn("error", ms[0])

    def test_messenger_split(self):
        self.make([{"role": "her", "blocks": [{"k": SAY, "t": "Привет."}], "t": 1}], texting=True)
        self.reply("а\n\nб")
        ch = C.send("c1", [{"k": SAY, "t": "Хай"}])
        self.assertEqual([m["blocks"] for m in ch["messages"][-2:]], [[{"k": SAY, "t": "а"}], [{"k": SAY, "t": "б"}]])

    def test_edit_truncates_and_resends(self):
        self.make([{"role": "her", "blocks": [{"k": SAY, "t": "Привет."}], "t": 1},
                   {"role": "user", "blocks": [{"k": SAY, "t": "Хай"}], "t": 2},
                   {"role": "her", "blocks": [{"k": SAY, "t": "Ну?"}], "t": 3},
                   {"role": "user", "blocks": [{"k": SAY, "t": "Ещё"}], "t": 4}])
        self.reply("Новое.")
        ch = C.edit("c1", 1, [{"k": SAY, "t": "Здравствуй"}])
        self.assertEqual([m["blocks"][0]["t"] for m in ch["messages"]], ["Привет.", "Здравствуй", "Новое."])

    def test_delete_one_message(self):
        self.make([{"role": "her", "blocks": [{"k": SAY, "t": "Привет."}], "t": 1},
                   {"role": "user", "blocks": [{"k": SAY, "t": "Хай"}], "t": 2}])
        ch = C.delete("c1", 1)
        self.assertEqual(len(ch["messages"]), 1)


class Macros(unittest.TestCase):
    def test_macros_replaced(self):
        self.assertEqual(C.macros("{{char}} пишет {{user}}. {{User}}!", "Лина", "Макс"), "Лина пишет Макс. Макс!")

    def test_system_text_uses_names(self):
        s = C.system_text({"name": "Лина", "description": "{{char}} знает {{user}}"}, {"name": "Макс"}, [])
        self.assertIn("Лина знает Макс", s)


if __name__ == "__main__":
    unittest.main()


class GamesPerCharacter(unittest.TestCase):
    """Up to 3 saved games per character: a 4th drops the one he has not played the longest, after he confirms."""
    def setUp(self):
        self.saved = C.CHATS
        C.CHATS = tempfile.mkdtemp()

    def tearDown(self):
        C.CHATS = self.saved

    def game(self, gid, char, last_t):
        C._save({"id": gid, "char": char, "name": "Вера", "created": 1, "player": "",
                 "messages": [{"role": "her", "blocks": [{"k": SAY, "t": "реплика " + gid}], "t": last_t}]})

    def test_room_while_under_the_limit(self):
        self.game("g1", "alisa", 10); self.game("g2", "alisa", 20); self.game("x1", "akira", 5)
        self.assertIsNone(C.room_for("alisa"))

    def test_fourth_asks_to_drop_the_least_played(self):
        self.game("g1", "alisa", 30); self.game("g2", "alisa", 10); self.game("g3", "alisa", 20)
        ask = C.room_for("alisa")
        self.assertEqual(ask["id"], "g2")
        self.assertIn("реплика g2", ask["last"])
        self.assertEqual(len(C.list_chats()), 3)            # nothing dropped before he says yes

    def test_confirmed_drop_frees_a_slot(self):
        self.game("g1", "alisa", 30); self.game("g2", "alisa", 10); self.game("g3", "alisa", 20)
        self.assertIsNone(C.room_for("alisa", drop="g2"))
        self.assertEqual(sorted(c["id"] for c in C.list_chats()), ["g1", "g3"])

    def test_a_stale_confirmation_drops_nothing(self):
        self.game("g1", "alisa", 30); self.game("g2", "alisa", 10); self.game("g3", "alisa", 20)
        self.assertEqual(C.room_for("alisa", drop="g1")["id"], "g2")
        self.assertEqual(len(C.list_chats()), 3)
