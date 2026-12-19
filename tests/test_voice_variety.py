import copy, os, random, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
import proxy  # noqa: E402
import engine as K  # noqa: E402
import initiative as INIT  # noqa: E402
import prompts as P  # noqa: E402


def ignored_x(q):
    x = INIT.neutral_x(); x.update(ignored_question=1.0, her_question=q); return x


class IgnoredQuestionOnce(unittest.TestCase):
    """She points out an unanswered question once; ignored again right after, she lets it go (no re-asking loop)."""
    def test_second_ignore_in_a_row_not_noticed(self):
        s = K.fresh_state(proxy.profile_start(proxy.load_profiles()["default"]))
        head = P.NOTICED_IGNORED.split("{")[0]
        v1 = K.core_step(s, ignored_x("мы выходим сегодня?"), 0.05, random.Random(1))
        v2 = K.core_step(s, ignored_x("мы выходим или ждём до утра?"), 0.05, random.Random(2))
        self.assertTrue(any(n.startswith(head) for n in v1["noticed"]))
        self.assertFalse(any(n.startswith(head) for n in v2["noticed"]))

    def test_answered_then_ignored_noticed_again(self):
        s = K.fresh_state(proxy.profile_start(proxy.load_profiles()["default"]))
        head = P.NOTICED_IGNORED.split("{")[0]
        K.core_step(s, ignored_x("а ты?"), 0.05, random.Random(1))
        K.core_step(s, INIT.neutral_x(), 0.05, random.Random(2))
        v3 = K.core_step(s, ignored_x("куда идём?"), 0.05, random.Random(3))
        self.assertTrue(any(n.startswith(head) for n in v3["noticed"]))


class BodyHabituation(unittest.TestCase):
    """A body state that holds for several moves is shown in passing, not in every gesture."""
    def scared(self):
        return {"minutes": 5, "activity": "calm", "crowd": 1.0, "fear_of": "чужие люди"}

    def test_same_state_counts_moves(self):
        s = {}
        prof = K.body_profile({"fears": {"crowd": 0.9}})
        K.body_step(s, self.scared(), prof); self.assertEqual(s["body"]["held"], 1)
        K.body_step(s, self.scared(), prof); K.body_step(s, self.scared(), prof)
        self.assertEqual(s["body"]["held"], 3)

    def test_lines_switch_to_used(self):
        b = dict(fatigue=0.0, hunger=0.0, cold=0.0, pain=0.0, fear=0.5, fear_of="чужие люди", held=1)
        fresh = proxy.body_lines({"body": b}, "Макс")
        self.assertTrue(fresh[0].startswith(P.D_BODY.split("{")[0]))
        used = proxy.body_lines({"body": dict(b, held=3)}, "Макс")
        self.assertTrue(used[0].startswith(P.D_BODY_USED.split("{")[0]))
        self.assertIn("страх", used[0])


class AuthorText(unittest.TestCase):
    """The player's *narration* is the scene's truth, explained to the sensor and to the memory planner."""
    def test_prompts_explain_narration(self):
        import ev2mem
        self.assertIn(P.AUTHOR_TEXT.split("{")[0][:40], P.SENSOR_SCENE_ADD)
        self.assertIn("авторск", ev2mem.PLANNER)

    def claim_call(self, claim):
        return lambda msgs, **k: ({"queries": [], "claims": [{"text": claim, "q": "?"}]}, {})

    def test_claim_from_narration_dropped(self):
        import ev2mem
        move = ("Баул, одень её нормально. От меня ещё булка пресса будет, сублимат.\n\n"
                "*Макс кидает на стол кирпичик сублимированного блока - Вере выдавали кусок в 100 грамм в день*")
        out = ev2mem.plan(self.claim_call("что Вере выдавали по 100 грамм сублимированного блока в день"), "Вера", "Макс", "", move)
        self.assertEqual(out["claims"], [])

    def test_claim_from_speech_kept(self):
        import ev2mem
        move = "*Макс садится рядом*\n\nГоворят, твой брат теперь в Казани живёт."
        out = ev2mem.plan(self.claim_call("её брат теперь живёт в Казани"), "Вера", "Макс", "", move)
        self.assertEqual(len(out["claims"]), 1)


class SceneSilence(unittest.TestCase):
    """Silent in a live scene is a wordless beat she still plays, not «(не отвечает)»; in texting she just doesn't reply."""
    def test_scene_silent_becomes_wordless_beat(self):
        v = {"mode": "silent", "mode_ru": "молчит", "n_msgs": 0, "scene": True}
        self.assertTrue(proxy.scene_silence(v))
        self.assertEqual(v["mode_ru"], P.SILENT_SCENE); self.assertEqual(v["n_msgs"], 1)

    def test_texting_silent_stays_silent(self):
        v = {"mode": "silent", "mode_ru": "молчит", "n_msgs": 0}
        self.assertFalse(proxy.scene_silence(v)); self.assertEqual(v["n_msgs"], 0)


if __name__ == "__main__":
    unittest.main()


class StuckDetail(unittest.TestCase):
    """A scene detail in 2 of her last 4 replies, used a third time, is a stuck record: the reply is redone.
    One reuse is how scenes read; «за гребёнкой снова скрипит металл» in every reply is not."""
    def state(self, olds):
        return {"history": [x for t in olds for x in ({"who": "Мия", "text": "идём"}, {"who": "Эми", "text": t})]}

    def check(self, olds):
        v = {"scene": True, "mode": "guarded", "disclosure": "", "n_msgs": 1}
        reply = {"messages": ["*За гребёнкой снова скрипит металл, Вера вздрагивает.*\n\n«Что это?»"]}
        return proxy.hard(K.validate(v, reply, self.state(olds)))

    def test_third_time_is_rejected(self):
        olds = ["*За гребёнкой снова скрипит металл.*\n\n«Ой.»", "*Она идёт молча.*\n\n«Далеко?»",
                "*За гребёнкой снова скрипит металл, она жмётся.*\n\n«Страшно.»"]
        self.assertTrue(any("деталь" in e for e in self.check(olds)))

    def test_second_time_is_fine(self):
        olds = ["*Она идёт молча.*\n\n«Далеко?»", "*За гребёнкой снова скрипит металл.*\n\n«Ой.»"]
        self.assertFalse(any("деталь" in e for e in self.check(olds)))

    def stuck(self, new, olds):
        return K.stuck_details([new], olds)

    def test_same_gesture_in_other_word_forms(self):
        # the blanket of the night scene: never the same three words in a row, always the same gesture
        olds = ["*Она подтягивает одеяло к подбородку и поворачивается на бок.*",
                "*Вера молча ест суп.*",
                "*Одеяло она подтягивает выше, к самому подбородку, и только потом выдыхает.*"]
        self.assertTrue(self.stuck("*Она снова подтянула одеяло до подбородка и замерла.*", olds))

    def test_one_shared_pair_is_how_scenes_read(self):
        olds = ["*Она обхватывает кружку ладонями.*", "*Вера смотрит в окно.*", "*Она обхватила кружку и пьёт.*"]
        self.assertFalse(self.stuck("*Вера обхватывает кружку, глядя на огонь.*", olds))

    def test_her_name_is_not_a_detail(self):
        K.NAMES = {"алиса"}
        try:
            olds = ["*Вера вздрагивает, прижимая кейс.*", "*Вера вздрагивает и молчит.*"]
            self.assertFalse(self.stuck("*Вера вздрагивает от скрипа двери.*", olds))
        finally: K.NAMES = set()


class RetryNoteNames(unittest.TestCase):
    def test_retry_note_uses_real_names(self):
        note = proxy.retry_note([P.CHECK_NOT_REPLYING], "Макс", "Вера")
        self.assertNotIn("Мии", note); self.assertIn("Макс", note)


class WorldFactsAreNews(unittest.TestCase):
    """What he tells about the world or a thing in front of them is news, not a claim about her past to doubt."""
    def test_planner_claims_only_her_past(self):
        import ev2mem
        self.assertNotIn("прошлом или о мире", ev2mem.PLANNER)
        self.assertIn("новость", ev2mem.PLANNER)


class OfferNotYetDone(unittest.TestCase):
    def test_scene_format_explains_timing(self):
        self.assertIn("ещё не", P.SCENE_FORMAT)


class NoReadyMadeGestures(unittest.TestCase):
    """A fear line says what pulls her, not which gesture to make: a named gesture is copied («вцепляется в рукав» ×9)."""
    def test_seek_and_alone_name_no_gesture(self):
        for t in (P.D_BODY_SEEK, P.D_BODY_ALONE):
            for g in ("рукав", "руку", "вцеп", "глазами"): self.assertNotIn(g, t)

    def test_care_line_is_not_another_characters_manner(self):
        for g in ("ворч", "подкалыв", "отмахив"): self.assertNotIn(g, P.NOTICED_CARE)
        for g in ("отшутись", "иронию"): self.assertNotIn(g, P.D_MASK_ON)


class NoQuestionTwiceRunning(unittest.TestCase):
    """She asked him something last reply: this reply goes without a question (unless urgent); the next one is free."""
    def test_hold_after_asking(self):
        s = K.fresh_state(proxy.profile_start(proxy.load_profiles()["default"]))
        K.feedback(s, {"asked": "мы выходим сегодня?"})
        v1 = K.core_step(s, INIT.neutral_x(), 0.05, random.Random(1))
        K.feedback(s, {"asked": ""})
        v2 = K.core_step(s, INIT.neutral_x(), 0.05, random.Random(2))
        v3 = K.core_step(s, INIT.neutral_x(), 0.05, random.Random(3))
        self.assertTrue(v1["hold_q"]); self.assertFalse(v2["hold_q"]); self.assertFalse(v3["hold_q"])


class SmallQuestionsLetGo(unittest.TestCase):
    """«А это точно говядина?» is not a question she waits on; an answer in his narration is an answer."""
    def test_prompts(self):
        self.assertIn("правда ждёт", P.SELF_REPORT)
        self.assertIn("звёздочк", P.SENSOR_HER_QUESTION)
        self.assertNotIn("обязательно", P.D_NOTICED)
        self.assertIn("отпуст", P.NOTICED_IGNORED)


class MemoryRuleOnlyWithMemory(unittest.TestCase):
    """«Не помнишь — так и скажи» only on a turn that asked her memory: otherwise «давно не ела?» got «не помню»."""
    def test_no_memory_no_rule(self):
        import ev2mem
        self.assertEqual(proxy.memory_lines([]), [])
        self.assertEqual(proxy.memory_lines(["Про «брат» ты ничего не помнишь."])[-1], ev2mem.VOICE_RULE)

    def test_old_canon_tail_rendered_as_scope(self):
        old = "КАНОН (не противоречь и не добавляй нового сверх этого): Вера, 24 года; биофак. Чего нет в каноне — не выдумывай, уклоняйся."
        new = proxy.canon_text(old)
        self.assertIn("Вера, 24 года; биофак", new)
        self.assertNotIn("не выдумывай", new); self.assertNotIn("уклоняйся", new)
        self.assertIn("быт", new)


class SceneMaskWithoutQuestion(unittest.TestCase):
    """No question in a scene move: nothing to dodge, so no dodge form and no «уйти от ответа» register."""
    P_SCENE = {"show_actions": True, "messenger_style": False,
               "mode_ru": {"joke_deflect": "смутиться и уйти от ответа: спросить о чём-то рядом"}}

    def v(self):
        return {"mode": "joke_deflect", "mode_ru": "x", "mask": True, "mask_probe": True, "mask_form": P.MASK_FORMS_SHY["change_subject"]}

    def test_no_question_quiet(self):
        v = self.v(); proxy.scene_verdict(v, self.P_SCENE, "*Макс разжигает печь.* Глянь в ведре.")
        self.assertEqual(v["mask_form"], P.MASK_QUIET); self.assertFalse(v["mask_probe"])
        self.assertNotIn("уйти от ответа", v["mode_ru"])
        self.assertNotIn("НЕ отвечай", P.D_MASK_QUIET)

    def test_question_keeps_form(self):
        v = self.v(); proxy.scene_verdict(v, self.P_SCENE, "Давно на поверхности была?")
        self.assertEqual(v["mask_form"], P.MASK_FORMS_SHY["change_subject"])
        self.assertIn("уйти от ответа", v["mode_ru"])


class IntimacyLineOnlyNearFlirt(unittest.TestCase):
    """«Не готова к близости» only when flirt is in the air (this move or the last one or two), not on every warm turn."""
    def test_flirt_heat(self):
        s = K.fresh_state(proxy.profile_start(proxy.load_profiles()["default"]))
        x = INIT.neutral_x()
        self.assertFalse(K.core_step(s, dict(x), 0.05, random.Random(1))["flirty"])
        self.assertTrue(K.core_step(s, dict(x, flirt=0.7), 0.05, random.Random(2))["flirty"])
        self.assertTrue(K.core_step(s, dict(x), 0.05, random.Random(3))["flirty"])
        K.core_step(s, dict(x), 0.05, random.Random(4))
        self.assertFalse(K.core_step(s, dict(x), 0.05, random.Random(5))["flirty"])

    def test_line_needs_flirt(self):
        v = {"intimacy_ready": False, "mode": "warm_open"}
        self.assertFalse(proxy.not_ready_line(dict(v, flirty=False)))
        self.assertTrue(proxy.not_ready_line(dict(v, flirty=True)))


class ApologyEasesWithTrust(unittest.TestCase):
    """A timid girl apologises for herself with strangers; the closer she is to him, the less of that habit is left.
    The line describes where she is, not what to say."""
    p = {"apologizes": True}

    def test_stranger_keeps_the_habit(self):
        self.assertIsNone(proxy.ease_line(self.p, {"trust": 0.2}, "Макс"))

    def test_habit_fades_as_trust_grows(self):
        mid, high = proxy.ease_line(self.p, {"trust": 0.33}, "Макс"), proxy.ease_line(self.p, {"trust": 0.45}, "Макс")
        self.assertTrue(mid and high and mid != high)
        self.assertIn("Макс", high)
        self.assertNotIn("«", mid + high)          # no ready-made words to cling to

    def test_only_for_a_character_who_apologises(self):
        self.assertIsNone(proxy.ease_line({}, {"trust": 0.5}, "Макс"))


class PlanBeforeWriting(unittest.TestCase):
    """The voice first notes for itself what is going on, what she wants, what she brings and what of her past fits,
    then writes: the same for any character, in a scene and in a chat. Off unless the config or the request asks."""
    def test_scene_plan_comes_before_the_beats(self):
        f = proxy.scene_format({}, {"plan": True})
        self.assertIn('"think"', f)
        self.assertLess(f.index('"think"'), f.index('"beats"'))
        self.assertNotIn('"think"', proxy.scene_format({}, {}))

    def test_messenger_plan_comes_before_the_messages(self):
        p = {"messenger_style": True}
        f = proxy.messenger_format(p, {"mode": "warm_open", "plan": True}, [])
        self.assertLess(f.index('"think"'), f.index('"messages"'))
        self.assertNotIn('"think"', proxy.messenger_format(p, {"mode": "warm_open"}, []))

    def test_voice_options_from_config_and_request(self):
        saved = proxy.CFG.get("voice")
        try:
            proxy.CFG["voice"] = {"plan": True, "thinking": False, "temperature": 1.3}
            o = proxy.voice_options({})
            self.assertTrue(o["plan"])
            self.assertEqual(proxy.voice_body(o), {"thinking": {"type": "disabled"}, "temperature": 1.3})
            o = proxy.voice_options({"thymos": {"voice": {"thinking": True}}})
            self.assertEqual(proxy.voice_body(o), {})            # thinking on: temperature does nothing there
        finally:
            if saved is None: proxy.CFG.pop("voice", None)
            else: proxy.CFG["voice"] = saved

    def test_defaults_are_todays_voice(self):
        saved = proxy.CFG.pop("voice", None)
        try:
            o = proxy.voice_options({})
            self.assertFalse(o["plan"]); self.assertEqual(proxy.voice_body(o), {})
        finally:
            if saved is not None: proxy.CFG["voice"] = saved


class InventedWords(unittest.TestCase):
    """Words that are not Russian at all («штановатом», «абшаковать») come from a voice running hot (DeepSeek without its
    thinking mode, high temperature): there two in one reply are gibberish and the reply is redone. With thinking on
    such words are rare real ones («никуман в комбини»): only logged."""
    def errs(self, text, hist=(), hot=False):
        s = {"history": [{"who": "Мия", "text": h} for h in hist]}
        return K.validate({"mode": "warm_open", "disclosure": "", "n_msgs": 3, "hot": hot}, {"messages": [text]}, s)

    def test_gibberish_is_redone_when_hot(self):
        e = proxy.hard(self.errs("Режимный, постоянный, икота в штановатом. Коррект их абшаковать.", hot=True))
        self.assertTrue(any("штановатом" in x and "абшаковать" in x for x in e))

    def test_loanwords_are_only_logged_when_thinking(self):
        e = self.errs("Последний никуман в комбини, представляешь.")
        self.assertFalse(any("никуман" in x for x in proxy.hard(e)))
        self.assertTrue(any("никуман" in x for x in e))

    def test_one_odd_word_is_only_logged_even_hot(self):
        e = self.errs("Последний никуман на сегодня.", hot=True)
        self.assertFalse(any("никуман" in x for x in proxy.hard(e)))

    def test_rare_real_words_pass(self):
        e = self.errs("Она делает полшага назад, что-нибудь бормочет про криохранилище и термобелье.", hot=True)
        self.assertFalse(any("русском" in x or "словарю" in x for x in e))

    def test_his_words_are_hers_to_use(self):
        e = self.errs("Абшаковать? Штановатом? Это что вообще значит?", hist=["Давай абшаковать штановатом"], hot=True)
        self.assertFalse(any("абшаковать" in x for x in e))
