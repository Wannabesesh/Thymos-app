import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
import initiative as I  # noqa: E402

H = 3600.0
NOW = 1_800_000_000.0


class Zero:                                   # rng that always "fires"
    def random(self): return 0.0


class Never:
    def random(self): return 0.999


TEXTING = {"messenger_style": True, "genome": {"vulnerability": 0.3, "grudge": 0.3, "loneliness": 0.6}}
FEEL = {"warmth": 0.5, "irritation": 0.0, "trust_neg": 0.0}


def rules(**kw):
    r = {"freq": "sometimes", "quiet": [23, 9], "hour": 14.0, "day": "2026-12-17", "last_player": NOW - 10 * H, "last_any": NOW - 10 * H}
    r.update(kw); return r


class Due(unittest.TestCase):
    def test_scene_never(self):
        self.assertIsNone(I.due({"show_actions": True}, FEEL, {}, None, rules(), NOW, Zero())[0])

    def test_quiet_hours_wrap(self):
        for h in (2.0, 23.5):
            self.assertIsNone(I.due(TEXTING, FEEL, {}, None, rules(hour=h), NOW, Zero())[0], h)
        self.assertEqual(I.due(TEXTING, FEEL, {}, None, rules(hour=12.0), NOW, Zero())[0], "first")
        self.assertIsNone(I.due(TEXTING, FEEL, {}, None, rules(quiet=[13, 15], hour=14.0), NOW, Zero())[0])
        self.assertEqual(I.due(TEXTING, FEEL, {}, None, rules(quiet=[13, 15], hour=16.0), NOW, Zero())[0], "first")

    def test_asleep_never(self):
        self.assertIsNone(I.due(TEXTING, FEEL, {}, {"asleep": True}, rules(), NOW, Zero())[0])

    def test_daily_cap(self):
        init = {"day": "2026-12-17", "count": 3, "last": NOW - 20 * H}
        self.assertIsNone(I.due(TEXTING, FEEL, init, None, rules(freq="often"), NOW, Zero())[0])
        init["day"] = "2026-12-16"                       # yesterday's count does not hold today
        self.assertEqual(I.due(TEXTING, FEEL, init, None, rules(freq="often"), NOW, Zero())[0], "first")

    def test_no_two_in_a_row(self):
        init = {"day": "2026-12-17", "count": 1, "last": NOW - 5 * H}      # her message after his last one
        self.assertIsNone(I.due(TEXTING, FEEL, init, None, rules(last_player=NOW - 9 * H), NOW, Zero())[0])

    def test_anxious_nudge_once(self):
        p = dict(TEXTING, genome=dict(TEXTING["genome"], vulnerability=0.7))
        init = {"day": "2026-12-17", "count": 1, "last": NOW - 3.5 * H}
        self.assertEqual(I.due(p, FEEL, init, None, rules(last_player=NOW - 9 * H), NOW, Zero())[0], "nudge")
        self.assertIsNone(I.due(p, FEEL, dict(init, last=NOW - 2 * H), None, rules(last_player=NOW - 9 * H), NOW, Zero())[0])
        self.assertIsNone(I.due(p, FEEL, dict(init, nudged=True), None, rules(last_player=NOW - 9 * H), NOW, Zero())[0])

    def test_reply_clears_waiting(self):
        init = {"day": "2026-12-17", "count": 1, "last": NOW - 9 * H, "nudged": True}
        self.assertEqual(I.due(TEXTING, FEEL, init, None, rules(last_player=NOW - 8 * H, last_any=NOW - 8 * H), NOW, Zero())[0], "first")

    def test_grudge_after_fight(self):
        fight = dict(FEEL, irritation=0.6)
        proud = dict(TEXTING, genome=dict(TEXTING["genome"], grudge=0.7))
        self.assertIsNone(I.due(proud, fight, {}, None, rules(), NOW, Zero())[0])
        self.assertEqual(I.due(TEXTING, fight, {}, None, rules(), NOW, Zero())[0], "first")

    def test_min_silence(self):
        self.assertIsNone(I.due(TEXTING, FEEL, {}, None, rules(last_any=NOW - 1 * H), NOW, Zero())[0])
        self.assertIsNone(I.due(TEXTING, FEEL, {}, None, rules(freq="rare", last_any=NOW - 6 * H), NOW, Zero())[0])

    def test_chance_can_say_not_now(self):
        self.assertIsNone(I.due(TEXTING, FEEL, {}, None, rules(), NOW, Never())[0])

    def test_no_burst_after_downtime(self):
        init, fired = {}, 0
        r = rules(freq="often", last_player=NOW - 48 * H, last_any=NOW - 48 * H)
        for _ in range(10):
            kind, _why = I.due(TEXTING, FEEL, init, None, r, NOW, Zero())
            if kind:
                fired += 1; init = I.record(init, kind, r, NOW)
        self.assertEqual(fired, 1)

    def test_record_counts_per_day(self):
        r = rules()
        init = I.record({}, "first", r, NOW)
        self.assertEqual((init["day"], init["count"], init["last"], init["nudged"]), ("2026-12-17", 1, NOW, False))
        init = I.record(init, "nudge", r, NOW + H)
        self.assertEqual((init["count"], init["nudged"]), (2, True))


class NeutralReading(unittest.TestCase):
    def test_neutral_x_has_every_required_field(self):
        import engine as K
        x = I.neutral_x()
        for k in K.X_SCHEMA["required"]:
            self.assertIn(k, x)
        self.assertEqual(x["insult"], 0.0)


class DeletedInitiative(unittest.TestCase):
    def test_deleted_init_not_waiting(self):
        import random
        p = {"messenger_style": True, "genome": {"vulnerability": 0.9, "loneliness": 1.0}}
        rules = {"freq": "often", "quiet": [0, 0], "hour": 14.0, "day": "d", "last_player": 100.0, "last_any": 100.0, "last_init": 0}
        init = {"day": "d", "count": 1, "last": 200.0, "nudged": False}
        class Fire:
            def random(self): return 0.0
        kind, why = I.due(p, {"warmth": 0.5}, init, None, rules, 100.0 + 30 * 3600, Fire())
        self.assertEqual(kind, "first", why)


if __name__ == "__main__":
    unittest.main()
