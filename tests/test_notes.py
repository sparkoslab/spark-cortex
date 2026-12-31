"""Reading and changing one Markdown file."""
import unittest

from spark_cortex import notes

OBSIDIAN = """---
aliases:
  - The big one
  - "Second: name"
tags: [printer, "3d", a/b]
cssclasses: wide   # mine
description: 'It''s here'
nested:
  deep: 1
---
# My Title #
- [ ] first task with [[Other Note|shown]] and `[[not this]]`
Text #inline and [[Folder/Deep#Heading]] ![[picture.png]] http://x.example/#nottag

```
[[nor this]] #nor-this
```
"""


class Reading(unittest.TestCase):
    def test_an_obsidian_note(self):
        n = notes.read(OBSIDIAN, "my-note")
        self.assertEqual((n["title"], n["description"], n["type"]), ("My Title", "It's here", "note"))
        self.assertEqual(n["aliases"], ["The big one", "Second: name"])
        self.assertEqual(n["tags"], ["printer", "3d", "a/b", "inline"])
        self.assertEqual(n["links"], ["Other Note", "Folder/Deep", "picture.png"])

    def test_without_properties(self):
        n = notes.read("- [x] just a line\n", "level_the-bed")
        self.assertEqual((n["title"], n["description"]), ("Level the bed", "just a line"))
        for odd in ("", "---", "---\n", "---\nno end\n# T", "\ufeff---\ntype: rule\n---\nx", "---\n---\n", "\x00\x01", "---\n: :\n- - -\n[\n---\nbody"):
            notes.read(odd, "x")
        self.assertEqual(notes.read("\ufeff---\r\ntype: Rule\r\n---\r\nx", "x")["type"], "rule")

    def test_names(self):
        for given, name in (("Level the Bed!", "level-the-bed"), ("  Café / Größe ", "café-größe"), ("プリンター", "プリンター"), ("../../etc/passwd", "etc-passwd"), ("...", "note"), ("CON", "con-note"), ("a" * 500, "a" * 120)):
            self.assertEqual(notes.slug(given), name)
        for given, name in (("[[a/b|c]]", "a/b"), ("x.md", "x"), ("[[x#y]]", "x"), (None, "")):
            self.assertEqual(notes.link_name(given), name)


class Changing(unittest.TestCase):
    def test_only_what_is_asked(self):
        new = notes.change(OBSIDIAN, {"description": "New: one", "updated": "2026-01-01T00:00:00Z", "tags": None})
        self.assertIn('description: "New: one"\n', new)
        self.assertIn('  - "Second: name"\ncssclasses: wide   # mine\n', new)
        self.assertIn("nested:\n  deep: 1\nupdated: 2026-01-01T00:00:00Z\n---\n# My Title", new)
        self.assertNotIn("tags:", new)
        self.assertEqual(notes.split(new)[1], notes.split(OBSIDIAN)[1])

    def test_every_value_comes_back(self):
        for v in ("plain", "true", "12", "a: b", "#x", "- x", '"q"', "it's", "é ü 漢", "[x]", " pad ", "x # y", "null", "back\\slash", "1.5", "two\nlines"):
            self.assertEqual(notes.properties(notes.split(notes.change("body", {"k": v}))[0])["k"], v)
        v = ["a b", "c, d", "true", '"q"', "it's", "[[x]]"]
        self.assertEqual(notes.properties(notes.split(notes.change("body", {"k": v}))[0])["k"], v)

    def test_windows_line_ends_stay(self):
        self.assertEqual(notes.change("---\r\na: 1\r\n---\r\nx\r\n", {"b": "z"}), "---\r\na: 1\r\nb: z\r\n---\r\nx\r\n")


if __name__ == "__main__":
    unittest.main()
