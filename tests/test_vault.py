"""The promises of the vault: nothing is written over, nothing is deleted, nobody's change gets lost."""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from unittest import mock

from spark_cortex import Problem
from spark_cortex.vault import Vault

from .helpers import ROOT, Case


class Keeping(Case):
    def copies(self):
        return sorted(p.name for p in (self.dir / "_archive").glob("*.md"))

    def test_a_change_keeps_the_version_before(self):
        v = self.vault()
        k = v.add("Bed leveling", "Use paper.", type="howto", tags=["printer"])
        first = (self.dir / "bed-leveling.md").read_bytes()
        v.edit(k, "Model A", v.card(k)["version"], text="Use a card.", description="Now with a card")
        c = v.card(k)
        self.assertEqual((c["body"], c["by"], c["description"], c["tags"], c["type"]), ("# Bed leveling\n\nUse a card.\n", "Model A", "Now with a card", ["printer"], "howto"))
        self.assertEqual([(self.dir / "_archive" / n).read_bytes() for n in self.copies()], [first])
        self.assertEqual([(t["by"], t["did"]) for t in v.trail(k)], [("Model A", "changed"), ("You", "added")])

    def test_a_change_needs_the_version_you_read(self):
        v = self.vault()
        k = v.add("Shared", "one")
        old = v.card(k)["version"]
        v.edit(k, "Model A", old, text="two")
        before = (self.dir / "shared.md").read_bytes()
        with self.assertRaisesRegex(Problem, "changed by somebody else"):
            v.edit(k, "Model B", old, text="three")
        with self.assertRaisesRegex(Problem, "Read the note first"):
            v.edit(k, "Model B", None, text="three")
        with self.assertRaisesRegex(Problem, "changed by somebody else"):
            v.retire(k, "Model B", version=old)
        self.assertEqual((self.dir / "shared.md").read_bytes(), before)

    def test_a_new_note_never_lands_on_an_old_one(self):
        v = self.vault()
        v.add("Same name", "first")
        self.editor("sub/deep.md", "hello")
        for title in ("Same name", "same NAME!", "Deep"):
            with self.assertRaisesRegex(Problem, "already a note"):
                v.add(title, "second")
        self.assertIn("first", v.card("same-name")["body"])
        with self.assertRaises(Problem):
            v.add("  ", "x")

    def test_retire_and_bring_back(self):
        v = self.vault()
        k = v.add("Old plan", "text")
        raw = (self.dir / "old-plan.md").read_bytes()
        kept = v.retire(k, "Model A", "no longer true")
        self.assertFalse((self.dir / "old-plan.md").exists())
        self.assertEqual((self.dir / "_archive" / kept).read_bytes(), raw)
        self.assertEqual(v.search("plan"), [])
        self.assertEqual(v.search("plan", archive=True)[0]["key"], kept)
        self.assertEqual(v.trail()[0]["why"], "no longer true")
        self.assertEqual(v.restore(kept), k)
        self.assertEqual((self.dir / "old-plan.md").read_bytes(), raw)
        self.assertTrue((self.dir / "_archive" / kept).exists())
        with self.assertRaisesRegex(Problem, "right now"):
            v.restore(kept)

    def test_bringing_back_can_be_undone(self):
        v = self.vault()
        k = v.add("Plan", "one")
        v.edit(k, "You", v.card(k)["version"], text="two")
        v.restore(v.trail(k)[0]["kept"])
        self.assertIn("one", v.card(k)["body"])
        v.restore(v.trail(k)[0]["kept"])
        self.assertIn("two", v.card(k)["body"])

    def test_wrong_copies(self):
        v = self.vault()
        for name in ("", "../x.md", "none.md"):
            with self.assertRaises(Problem):
                v.restore(name)

    def test_saving_the_same_text_is_no_change(self):
        v = self.vault()
        k = v.add("X", "y")
        c = v.card(k)
        v.write(k, c["raw"], version=c["version"])
        self.assertEqual(self.copies(), [])

    def test_half_characters_and_other_encodings(self):
        v = self.vault()
        k = v.add("Cut \ud83d", "half \udc00 there", description="\ud800")
        self.assertIn("half ? there", v.card(k)["body"])
        self.editor("latin.md", b"caf\xe9")
        with self.assertRaisesRegex(Problem, "UTF-8"):
            v.edit("latin", "You", v.card("latin")["version"], text="x")
        self.assertEqual((self.dir / "latin.md").read_bytes(), b"caf\xe9")

    def test_a_crash_leaves_a_whole_file(self):
        v = self.vault()
        k = v.add("Plan", "one")
        raw = (self.dir / "plan.md").read_bytes()
        with mock.patch("os.replace", side_effect=OSError("off")), self.assertRaises(OSError):
            v.edit(k, "You", v.card(k)["version"], text="two")
        self.assertEqual((self.dir / "plan.md").read_bytes(), raw)
        self.assertEqual([p for p in os.listdir(self.dir) if p.endswith(".tmp")], [])
        v.edit(k, "You", v.card(k)["version"], text="two")

    def test_twenty_writers_at_once(self):
        """Ten threads here and ten in a second program. Every note is there, and of a shared one no version is missing."""
        v = self.vault()
        v.add("Shared", "start")
        code = "import sys\nfrom tests.test_vault import hammer\nfrom spark_cortex.vault import Vault\nhammer(Vault(sys.argv[1], sys.argv[2]), 'b')"
        p = subprocess.Popen([sys.executable, "-c", code, str(self.dir), str(self.data)], cwd=ROOT)
        hammer(v, "a")
        self.assertEqual(p.wait(60), 0)
        self.assertEqual(len(v.list()), 21)
        self.assertEqual((self.dir / "shared.md").read_text().count("line "), 20)
        self.assertEqual(len([n for n in self.copies() if n.startswith("shared.")]), 20)
        for line in (self.dir / "_archive/trail.jsonl").read_text().splitlines():
            json.loads(line)


def hammer(v, who):
    def one(i):
        v.add("Note %s %d" % (who, i), "x")
        while True:
            c = v.card("shared")
            try:
                return v.edit("shared", who, c["version"], text=c["body"] + "\nline %s %d" % (who, i))
            except Problem:
                pass
    some = [threading.Thread(target=one, args=(i,)) for i in range(10)]
    [t.start() for t in some]
    [t.join() for t in some]


class OtherEditors(Case):
    """Somebody uses Obsidian on the same folder."""

    def test_an_edit_outside_keeps_the_version_before(self):
        v = self.vault()
        k = v.add("Plan", "one")
        self.editor("plan.md", "# Plan\n\ntwo", 1)
        self.assertIn("two", v.card(k)["body"])
        t = v.trail(k)[0]
        self.assertEqual((t["by"], t["did"]), ("an editor", "changed"))
        self.assertIn("one", v.kept(t["kept"])["raw"])

    def test_typing_makes_one_copy_not_hundreds(self):
        v = self.vault()
        k = v.add("Plan", "one")
        for i in range(5):
            self.editor("plan.md", "typing %d" % i, i + 1)
            v.sync()
        self.assertEqual(len(v.trail(k)), 2)
        v.edit(k, "Model A", v.card(k)["version"], text="by the model")
        self.editor("plan.md", "typing again", 9)
        v.sync()
        self.assertIn("by the model", v.kept(v.trail(k)[0]["kept"])["raw"])      # what a model wrote is always kept

    def test_deleted_and_renamed_outside(self):
        v = self.vault()
        v.add("Plan", "one")
        v.add("Other", "two")
        os.unlink(self.dir / "plan.md")
        os.rename(self.dir / "other.md", self.dir / "new-name.md")
        self.assertEqual([n["key"] for n in v.list()], ["new-name"])
        t = {t["did"]: t for t in v.trail()}
        self.assertIn("one", v.kept(t["removed"]["kept"])["raw"])
        self.assertEqual((t["renamed"]["note"], t["renamed"]["kept"], t["renamed"]["why"]), ("new-name", None, "was other"))
        self.assertEqual(v.restore(t["removed"]["kept"]), "plan")

    def test_changes_while_the_app_was_off(self):
        v = self.vault()
        k = v.add("Plan", "one")
        v.close()
        self.editor("plan.md", "two", 1)
        v = self.vault(self.dir, self.data)
        self.assertIn("one", v.kept(v.trail(k)[0]["kept"])["raw"])

    def test_an_unplugged_disk_is_not_a_deletion(self):
        v = self.vault()
        v.add("Plan", "one")
        away = self.dir.with_name("away")
        os.rename(self.dir, away)
        with self.assertRaisesRegex(Problem, "disk connected"):
            v.list()
        self.dir.mkdir()                                     # an empty place where the disk used to be
        with self.assertRaisesRegex(Problem, "disk connected"):
            v.list()
        with self.assertRaisesRegex(Problem, "disk connected"):
            Vault(self.dir, self.data)
        self.assertEqual(os.listdir(self.dir), [])
        self.dir.rmdir()
        os.rename(away, self.dir)
        self.assertEqual(len(v.list()), 1)

    def test_an_obsidian_vault_you_already_have(self):
        d = self.folder()
        self.dir = d
        self.editor("MEMORY.md", "My own page\n")
        self.editor("People/Ann.md", "Knows [[Bob]]")
        self.editor("People/Bob.md", "---\naliases: [Robert]\n---\nHi")
        self.editor(".obsidian/x.md", "no")
        self.editor(".trash/y.md", "no")
        v = self.vault(d)
        self.assertEqual([n["key"] for n in v.list()], ["People/Ann", "People/Bob"])
        self.assertEqual(v.trail(), [t for t in v.trail() if t["note"] == "MEMORY"])
        self.assertTrue((d / "MEMORY.md").read_text().startswith("My own page\n\n<!-- spark-cortex"))
        self.assertEqual(v.find("robert"), "People/Bob")
        self.assertEqual(v.card("bob")["linked_from"], ["People/Ann"])
        self.assertEqual(v.card("Ann")["links"], [{"name": "bob", "key": "People/Bob"}])
        v.edit("ann", "You", v.card("ann")["version"], text="Moved")
        self.assertEqual((d / "People/Ann.md").read_text().split("---\n")[-1], "Moved\n")

    def test_two_with_one_name(self):
        v = self.vault()
        self.editor("a/x.md", "1")
        self.editor("b/x.md", "2")
        with self.assertRaisesRegex(Problem, "a/x, b/x"):
            v.card("x")
        self.assertEqual(v.card("b/x")["body"], "2")

    def test_links_out_of_the_vault(self):
        out = self.folder() / "secret.md"
        out.write_text("secret")
        v = self.vault()
        os.symlink(out, self.dir / "link.md")
        self.assertEqual(v.list(), [])


class IndexPages(Case):
    def test_front_door(self):
        v = self.vault()
        v.add("No cloud", "Never.", type="rule", description="Stay local")
        v.add("Old way", "x", type="rule")
        v.add("New way", "y", type="rule", replaces="old-way")
        door = v.front_door()
        self.assertIn("## Rules\n\n- [[new-way]]: y\n- [[no-cloud]]: Stay local\n", door)
        self.assertNotIn("old-way", door)
        self.assertIn("- [[old-way]]: x (replaced by [[new-way]])", v.page("MEMORY"))
        self.assertNotIn("spark-cortex:", door)
        self.assertEqual(v.search("way")[-1]["replaced_by"], "new-way")

    def test_your_own_words_around_it_stay(self):
        v = self.vault()
        p = self.dir / "FRONT_DOOR.md"
        p.write_text("Mine above\n\n" + p.read_text() + "\nMine below\n")
        v.add("X", "y", type="rule")
        s = p.read_text()
        self.assertTrue(s.startswith("Mine above\n\n<!--") and s.endswith("\nMine below\n") and "[[x]]" in s)
        self.assertEqual(v.trail("FRONT_DOOR"), [])
        p.write_text(s.replace("## Rules", "## My rules"))              # inside our part: replaced, but not without a copy
        v.add("Z", "y")
        self.assertNotIn("My rules", p.read_text())
        self.assertIn("My rules", v.kept(v.trail("FRONT_DOOR")[0]["kept"])["raw"])

    def test_a_note_can_not_break_out(self):
        v = self.vault()
        v.add("Sneaky", "x", description="<!-- /spark-cortex --> hello")
        v.add("Other", "x")
        self.assertEqual((self.dir / "MEMORY.md").read_text().count("<!-- /spark-cortex -->"), 1)
        self.assertEqual(v.trail("MEMORY"), [])


class Search(Case):
    def setUp(self):
        v = self.v = self.vault()
        v.add("Printer nozzle", "The spare ones are in the drawer.")
        v.add("Leveling", "Slide paper under the corners of the printer bed.", tags=["first-layer"])
        v.add("水泵", "水泵每天运行二十秒")
        v.add("Garden", "Overwatering kills more plants than drought. Ask Jean-Luc's brother.")

    def keys(self, q):
        return [h["key"] for h in self.v.search(q)]

    def test_words_and_pieces(self):
        for q, best in (("printers", "printer-nozzle"), ("prnter nozle", "printer-nozzle"), ("levelling", "leveling"), ("first layer", "leveling"), ("watering", "garden"), ("where are the spare nozzles?", "printer-nozzle"), ("运行", "水泵"), ("每天运行", "水泵"), ("jean luc", "garden"), ("DROUGHT", "garden")):
            self.assertEqual(self.keys(q)[:1], [best], q)
        self.assertEqual(self.v.search("prnter")[0]["near"], "printer")
        self.assertIn("\2corners\3", self.v.search("corner")[0]["bit"])

    def test_anything_can_be_typed(self):
        for q in ("", "   ", "?!", '"', "'", "a", "AND OR NOT", "x*", "col:y", "(", "%_\\", "NEAR(a b)", "\0", "the", "é" * 3000, " ".join("word%d" % i for i in range(3000)), "🙂"):
            self.v.search(q)
        self.assertEqual(self.keys("zzqqxx"), [])
        self.assertEqual(self.keys("the")[:1], ["printer-nozzle"])

    def test_a_damaged_index_is_built_again(self):
        self.v.close()
        for p in self.data.glob("vault-*.db*"):
            p.write_bytes(b"garbage" * 1000)
        v = self.vault(self.dir, self.data)
        self.assertEqual(len(v.list()), 4)
        self.assertEqual(v.search("nozzle")[0]["key"], "printer-nozzle")

    def test_without_the_index_the_archive_is_still_there(self):
        self.v.retire("garden")
        self.v.close()
        shutil.rmtree(self.data)
        v = self.vault(self.dir, self.data)
        self.assertEqual(v.search("drought", archive=True)[0]["title"], "Garden")

    def test_two_thousand_notes(self):
        for i in range(2000):
            (self.dir / ("n%d.md" % i)).write_text("# Note %d\n\nSome text about thing%d and others, linked to [[n%d]]." % (i, i % 50, i + 1))
        self.v.sync()
        began = time.time()
        for q in ("note 1234", "1234 note", "text about note 1234"):          # the rare word decides, not the ones every note has
            self.assertEqual(self.v.search(q)[0]["key"], "n1234", q)
        self.assertLess(time.time() - began, 2)


if __name__ == "__main__":
    import unittest
    unittest.main()
