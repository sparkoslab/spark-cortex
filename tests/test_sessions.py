"""The conversation files: only ever longer, and readable by anything."""
import json
import subprocess
import sys
import threading

from spark_cortex import Problem, handoff
from spark_cortex.sessions import Sessions

from .helpers import ROOT, Case


class Eternal(Case):
    def sessions(self, d=None):
        self.dir = d or self.folder()
        s = Sessions(self.dir)
        self.addCleanup(s.close)
        return s

    def test_what_is_said_stays(self):
        s = self.sessions()
        self.assertEqual(s.add("main", "you", "Hello\nthere \u2028 \ud800", "You"), 1)
        before = (self.dir / "sessions/main.jsonl").read_bytes()
        self.assertEqual(s.add("main", "agent", "Hi", "Model A", used=["x"]), 2)
        after = (self.dir / "sessions/main.jsonl").read_bytes()
        self.assertTrue(after.startswith(before))
        self.assertEqual([json.loads(x)["text"] for x in after.split(b"\n")[1:3]], ["Hello\nthere \u2028 ?", "Hi"])
        s.close()
        t = self.sessions(self.dir).turns()
        self.assertEqual([(x["n"], x["who"], x["by"], x["used"]) for x in t], [(1, "you", "You", []), (2, "agent", "Model A", ["x"])])

    def test_recall_finds_every_model(self):
        s = self.sessions()
        id = s.create("Lamp repair")
        s.add(id, "agent", "The contacts are dirty", "Cloud model")
        s.add("main", "agent", "Clean the contact", "Local model")
        self.assertEqual({h["by"] for h in s.recall("contacts")}, {"Cloud model", "Local model"})
        self.assertEqual([h["session"] for h in s.recall("contacts", id="main")], ["main"])
        self.assertEqual([(x["id"], x["turns"], x["models"]) for x in s.list()], [("main", 1, ["Local model"]), ("lamp-repair", 1, ["Cloud model"])])

    def test_a_power_cut_in_the_middle_of_a_line(self):
        s = self.sessions()
        s.add("main", "you", "one", "You")
        with open(self.dir / "sessions/main.jsonl", "ab") as fh:
            fh.write(b'{"who": "agent", "te')
        self.assertEqual(s.add("main", "you", "two", "You"), 2)
        self.assertEqual([t["text"] for t in s.turns()], ["one", "two"])
        self.assertIn(b'"te\n{', (self.dir / "sessions/main.jsonl").read_bytes())

    def test_a_file_from_somewhere_else(self):
        s = self.sessions()
        lines = [{"session": "x", "title": "From another tool"}, {"who": "you", "text": "a"}, 5, {"who": "alien", "text": "b"}, {"who": "agent", "text": None}, {"who": "agent", "by": 7, "text": "c", "used": "no"}]
        (self.dir / "sessions/import.jsonl").write_text("\n".join(map(json.dumps, lines)) + "\nnot json\n")
        self.assertEqual([t["text"] for t in s.turns("import")], ["a", "c"])
        self.assertEqual(s.list()[1]["title"], "From another tool")
        (self.dir / "sessions/import.jsonl").write_text(json.dumps({"who": "you", "text": "changed by hand, and longer than all that was there before " * 20}) + "\n")
        self.assertEqual(len(s.turns("import")), 1)
        self.assertEqual(s.recall("import tool"), [])

    def test_wrong_names(self):
        s = self.sessions()
        for id in ("../x", "none", "A B", "/etc/passwd", 5):
            with self.assertRaises(Problem):
                s.turns(id)
            with self.assertRaises(Problem):
                s.add(id, "you", "x", "You")
        for who, text in (("root", "x"), ("you", " "), ("you", None)):
            with self.assertRaises(Problem):
                s.add("main", who, text, "You")
        with self.assertRaises(Problem):
            s.create(" ")
        self.assertEqual([s.create("Same"), s.create("Same")], ["same", "same-2"])

    def test_two_programs_write_at_once(self):
        s = self.sessions()
        code = "import sys\nfrom spark_cortex.sessions import Sessions\ns = Sessions(sys.argv[1])\nfor i in range(40): s.add('main', 'agent', 'b%d' % i, 'B')"
        p = subprocess.Popen([sys.executable, "-c", code, str(self.dir)], cwd=ROOT)
        some = [threading.Thread(target=lambda k=k: [s.add("main", "agent", "a%d-%d" % (k, i), "A") for i in range(10)]) for k in range(4)]
        [t.start() for t in some]
        [t.join() for t in some]
        self.assertEqual(p.wait(60), 0)
        t = s.turns(limit=1000)
        self.assertEqual((len(t), len({x["text"] for x in t}), [x["n"] for x in t]), (80, 80, list(range(1, 81))))


class Handoff(Case):
    def test_whole_messages_newest_first(self):
        v = self.vault()
        v.add("Never guess", "Look it up.", type="rule")
        v.add("Pump", "Runs 20 seconds.")
        v.add("Lamp", "Is broken.")
        s = Sessions(self.data)
        self.addCleanup(s.close)
        for i in range(600):
            s.add("main", "you" if i % 2 == 0 else "agent", "message %d %s" % (i, "about the pump " * 10), "You" if i % 2 == 0 else "Model A")
        p = handoff.pack(v, s, "main", 8192)
        self.assertLessEqual(p["tokens"], p["room"])
        self.assertGreater(p["tokens"], p["room"] * .8)
        self.assertEqual((p["left_out"] + len(p["turns"]), p["turns"][-1]["n"], p["notes"]), (600, 600, ["pump"]))
        self.assertIn("[[never-guess]]: Look it up.", p["text"])
        self.assertTrue(p["turns"][0]["text"].startswith("message %d " % (p["turns"][0]["n"] - 1)))
        m = handoff.messages(p)
        self.assertEqual([x["role"] for x in m[:3]], ["system", "user", "assistant"])
        self.assertNotIn("message 5", m[0]["content"])
        self.assertEqual(handoff.pack(v, s, "main", 1_000_000)["left_out"], 0)

    def test_a_question_longer_than_the_model(self):
        v = self.vault()
        s = Sessions(self.data)
        self.addCleanup(s.close)
        self.assertEqual(handoff.pack(v, s, "main", 2048)["turns"], [])
        s.add("main", "agent", "old", "A")
        s.add("main", "switch", "B took over", "B")
        s.add("main", "you", "long " * 9000, "You")
        p = handoff.pack(v, s, "main", 2048)
        self.assertEqual((p["too_big"], len(p["turns"]), p["left_out"]), (True, 1, 2))
        self.assertEqual([x["role"] for x in handoff.messages(p)], ["system", "user"])


if __name__ == "__main__":
    import unittest
    unittest.main()
