"""Game state files: written whole or not at all; a broken file is kept aside, not silently replaced by a new game."""
import glob, json, os, sys, tempfile, threading, unittest
from unittest import mock
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "core"))
import shared  # noqa: E402


class Storage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.fp = os.path.join(self.tmp.name, "state.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_crash_mid_write_keeps_old_file(self):
        shared.write_json(self.fp, {"trust": 0.7})
        def boom(obj, f, **kw): f.write('{"tru'); raise KeyboardInterrupt   # killed halfway through
        with mock.patch("json.dump", boom), self.assertRaises(KeyboardInterrupt):
            shared.write_json(self.fp, {"trust": 0.1})
        self.assertEqual(shared.read_json(self.fp), {"trust": 0.7})
        self.assertEqual(glob.glob(self.fp + "*.tmp"), [])                   # no litter left behind

    def test_broken_file_is_kept_aside(self):
        open(self.fp, "w", encoding="utf-8").write('{"trust": 0.')
        self.assertEqual(shared.read_json(self.fp, {}), {})
        kept = glob.glob(self.fp + ".corrupt-*")
        self.assertEqual(len(kept), 1)
        self.assertEqual(open(kept[0], encoding="utf-8").read(), '{"trust": 0.')
        self.assertFalse(os.path.exists(self.fp))

    def test_missing_file_is_just_default(self):
        self.assertEqual(shared.read_json(self.fp, {"a": 1}), {"a": 1})
        self.assertEqual(os.listdir(self.tmp.name), [])

    def test_parallel_writers_never_leave_partial_file(self):
        def w(i):
            for _ in range(30): shared.write_json(self.fp, {"i": i, "pad": "x" * 5000})
        ts = [threading.Thread(target=w, args=(i,)) for i in range(4)]
        for t in ts: t.start()
        for t in ts: t.join()
        self.assertIn(json.load(open(self.fp, encoding="utf-8"))["i"], range(4))
        self.assertEqual(glob.glob(self.fp + "*.tmp"), [])


if __name__ == "__main__":
    unittest.main()
