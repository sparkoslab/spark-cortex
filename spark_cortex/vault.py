"""The brain vault: a folder of Markdown notes that you, Obsidian and every AI model share.

What is promised here, and tested in tests/test_vault.py:
- A note is never written over without a copy of the version before it going to _archive first.
- Nothing is deleted. Retiring a note moves it to _archive.
- A change needs the version you read. If somebody else changed the note since, you get an error, not a lost edit.
- A change made in another editor is noticed the next time the vault is looked at, and the version before it is kept too."""
import hashlib
import json
import os
import re
import time
import unicodedata
from pathlib import Path

from . import Problem, files, notes
from .index import Index

ARCHIVE, TRAIL, PAGES = "_archive", "trail.jsonl", ("FRONT_DOOR.md", "MEMORY.md")
ORDER = ["rule", "now", "project", "howto", "reference", "person", "note", "idea"]
NAMES = {"rule": "Rules", "now": "Right now", "project": "Projects", "howto": "How to", "reference": "Facts to look up", "person": "People", "note": "Notes", "idea": "Ideas"}
SPELL = 600      # seconds. Editors save every few seconds while you type; one kept copy per ten minutes of typing is enough to go back
OPEN = "<!-- spark-cortex: this part is written by the app; put your own text above or below it. sum=%s -->"
MARK = re.compile(r"<!-- spark-cortex: this part [^\n]*? sum=(\w+) -->\n(.*?)<!-- /spark-cortex -->\n?", re.S)
YOU = "You"


def clean(s):
    """Half a character (it happens when text was cut in the wrong place) can't be saved as UTF-8."""
    return s.encode("utf-8", "replace").decode()


def sha(data):
    return hashlib.sha256(data).hexdigest()[:16]


class Vault:
    def __init__(self, folder, data):
        """folder: the notes. data: the app's own folder, for the search index and the lock."""
        self.root, self.data = Path(folder).expanduser().absolute(), files.private_folder(data)
        name = hashlib.sha256(str(self.root).encode()).hexdigest()[:10]
        self.index = Index(self.data / ("vault-%s.db" % name))          # one index per folder, so pointing the app at another vault doesn't mix them up
        self.alone = files.Alone(self.data / ("vault-%s.lock" % name))
        self.old = self.root / ARCHIVE
        if not self.index.state("seen"):
            files.private_folder(self.root)
            self.old.mkdir(exist_ok=True)
        self.sync()

    def close(self):
        self.index.close()

    # ---- keeping up with the folder ----
    def _there(self):
        if not self.old.is_dir():                                       # an unplugged disk must not look like "all notes were deleted"
            raise Problem("Can't find your vault at %s. Is the disk connected? If you moved it, start with --vault and the new folder. (The folder needs its %s folder.)" % (self.root, ARCHIVE), 503)

    def _walk(self):
        out = {}

        def failed(e):
            raise Problem("Can't read the vault folder (%s)" % e.strerror, 503)
        for at, folders, names in os.walk(self.root, onerror=failed):
            folders[:] = [f for f in folders if not f.startswith(".") and not (f == ARCHIVE and Path(at) == self.root)]
            for f in names:
                p = Path(at, f)
                if f.lower().endswith(".md") and not f.startswith(".") and not (f in PAGES and p.parent == self.root):
                    try:
                        st = p.stat()
                    except OSError:
                        continue
                    if p.is_symlink() and not p.resolve().is_relative_to(self.root.resolve()):
                        continue                                        # a link out of the vault is not a note
                    key = unicodedata.normalize("NFC", p.relative_to(self.root).as_posix()[:-3])
                    out[key] = (p, st.st_mtime_ns, st.st_size)
        return out

    def _news(self):
        there, known = self._walk(), {r["key"]: r for r in self.index.rows("SELECT key, stamp, size, sha FROM docs WHERE kind='note'")}
        return there, known, [k for k, (_, m, s) in there.items() if k not in known or (known[k]["stamp"], known[k]["size"]) != (m, s)], [k for k in known if k not in there]

    def sync(self):
        """Look at the folder and take over what changed since the last look."""
        self._there()
        first = not self.index.state("seen")
        copies = {f for f in os.listdir(self.old) if f.endswith(".md")}
        with self.index.lock:
            *_, new, gone = self._news()
            strange = copies - {r[0][4:] for r in self.index.rows("SELECT key FROM docs WHERE kind='old'")}
        if not (new or gone or strange or first):
            return
        with self.alone, self.index.together():
            there, known, new, gone = self._news()                      # again, now that nobody else writes
            for name in strange:
                self._index_copy(name)
            lost = {known[k]["sha"]: k for k in gone}
            for k in new:
                p, stamp, size = there[k]
                try:
                    raw = p.read_bytes()
                except OSError:
                    continue
                was = self.index.one("SELECT * FROM docs WHERE key=?", k)
                if was and was["sha"] == sha(raw):
                    self.index.put(k, "note", stamp=stamp, size=size)
                    continue
                since = None
                if was:
                    since = was["outside_at"]
                    if not since or time.time() - since > SPELL:
                        self._keep(k, (was["raw"] or "").encode(), "changed", "an editor")
                        since = time.time()
                elif not first:
                    since, from_ = time.time(), lost.pop(sha(raw), None)
                    if from_:
                        gone.remove(from_)
                        self.index.drop(from_)
                        self._note_down(k, "renamed", "an editor", why="was " + from_)
                    else:
                        self._note_down(k, "added", "an editor")
                self._index(k, raw, stamp, size, since)
            for k in gone:
                self._keep(k, (self.index.one("SELECT raw FROM docs WHERE key=?", k)["raw"] or "").encode(), "removed", "an editor")
                self.index.drop(k)
            self.index.set("seen", 1)
            self.index.bump()
            self._pages()

    def _index(self, key, raw, stamp, size, outside=None):
        text = raw.decode("utf-8", "replace")
        n = notes.read(text, key.rsplit("/", 1)[-1])
        self.index.put(key, "note", links=n["links"], title=n["title"], descr=n["description"], tags=" ".join(n["tags"]), body=n["body"], type=n["type"], stamp=stamp, size=size, sha=sha(raw), raw=text,
                       outside_at=outside, extra={k: n[k] for k in ("tags", "aliases", "replaces", "by", "updated")})

    def _index_copy(self, name):
        try:
            text = (self.old / name).read_bytes().decode("utf-8", "replace")
        except OSError:
            return
        n = notes.read(text, name.split(".")[0])
        self.index.put("old/" + name, "old", title=n["title"], descr=n["description"], tags=" ".join(n["tags"]), body=n["body"], type=n["type"], raw=text, extra={})

    # ---- the archive ----
    def _copy_name(self, key):
        base = "%s.%s" % (key.replace("/", "__"), time.strftime("%Y%m%d-%H%M%S", time.gmtime()))
        name, i = base + ".md", 2
        while (self.old / name).exists():
            name, i = "%s-%d.md" % (base, i), i + 1
        return name

    def _keep(self, key, raw, did, by, why=""):
        name = self._copy_name(key)
        files.create(self.old / name, raw)
        self._note_down(key, did, by, name, why)
        self._index_copy(name)
        return name

    def _note_down(self, key, did, by, kept=None, why=""):
        line = json.dumps({"at": files.now(), "by": by, "did": did, "note": key, "kept": kept, "why": why}, ensure_ascii=False)
        with open(self.old / TRAIL, "ab+") as fh:
            if fh.tell():
                fh.seek(-1, 2)
                line = line if fh.read(1) == b"\n" else "\n" + line      # the computer went off in the middle of the last one
            fh.write((line + "\n").encode())
            files.flush(fh)

    def trail(self, key=None):
        """What happened, newest first."""
        try:
            lines = (self.old / TRAIL).read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:
            lines = []
        out = []
        for line in reversed(lines):
            try:
                t = json.loads(line)
            except ValueError:
                continue
            if isinstance(t, dict) and t.get("note") and (key is None or t["note"] == key):
                out.append(t)
        return out

    def kept(self, name):
        """One archived copy, and the note as it is today."""
        r = self.index.one("SELECT * FROM docs WHERE key=? AND kind='old'", "old/" + str(name))
        if not r:
            raise Problem("There is no archived copy called %s" % name, 404)
        t = next((t for t in self.trail() if t.get("kept") == name), None) or {"note": re.sub(r"\.\d{8}-\d{6}(-\d+)?\.md$", "", name).replace("__", "/"), "at": "", "by": "", "did": "", "why": ""}
        today = self.index.one("SELECT raw, sha FROM docs WHERE key=? AND kind='note'", t["note"])
        return {**t, "kept": name, "title": r["title"], "raw": r["raw"], "today": today["raw"] if today else None, "version": today["sha"] if today else None}

    # ---- reading ----
    def find(self, name):
        """The key of a note by its name, the way [[links]] find it."""
        name = notes.link_name(name if isinstance(name, str) else "")
        low = name.lower()
        rows = self.index.rows("SELECT key, title, extra FROM docs WHERE kind='note'")
        for match in (lambda r: r["key"] == name, lambda r: r["key"].lower() == low, lambda r: r["key"].lower().rsplit("/", 1)[-1] == low,
                      lambda r: low in (a.lower() for a in json.loads(r["extra"])["aliases"]), lambda r: r["title"].lower() == low):
            got = [r["key"] for r in rows if match(r)]
            if len(got) == 1:
                return got[0]
            if got:
                raise Problem("There are %d notes called %s. Which one: %s?" % (len(got), name, ", ".join(sorted(got))), 409)
        raise Problem("There is no note called %s" % (name or "that"), 404)

    def _replaced(self):
        """{note: the newer note that takes its place}"""
        out, rows = {}, self.index.rows("SELECT key, extra FROM docs WHERE kind='note' AND extra NOT LIKE '%\"replaces\": []%'")
        for r in rows:
            for name in json.loads(r["extra"])["replaces"]:
                try:
                    k = self.find(name)
                except Problem:
                    continue
                if k != r["key"]:
                    out[k] = r["key"]
        return out

    def _brief(self, r, replaced):
        x = json.loads(r["extra"])
        return {"key": r["key"], "title": r["title"], "description": r["descr"], "type": r["type"], "tags": x["tags"], "by": x["by"], "updated": x["updated"] or files.now((r["stamp"] or 0) / 1e9), "replaced_by": replaced.get(r["key"])}

    def list(self):
        self.sync()
        replaced = self._replaced()
        rows = self.index.rows("SELECT key, title, descr, type, extra, stamp FROM docs WHERE kind='note' ORDER BY title COLLATE NOCASE, key")
        return [self._brief(r, replaced) for r in rows]

    def card(self, name):
        """One note with everything around it."""
        self.sync()
        with self.index.lock:
            key = self.find(name)
            r = self.index.one("SELECT * FROM docs WHERE key=?", key)
            x = json.loads(r["extra"])
            names = {key.lower(), key.lower().rsplit("/", 1)[-1], *(a.lower() for a in x["aliases"])}
            back = self.index.rows("SELECT DISTINCT src FROM links WHERE target IN (%s) AND src != ? ORDER BY src" % ",".join("?" * len(names)), *names, key)
            links = []
            for t in self.index.rows("SELECT target FROM links WHERE src=?", key):
                try:
                    links.append({"name": t[0], "key": self.find(t[0])})
                except Problem:
                    links.append({"name": t[0], "key": None})
            titles = {k["key"]: k["title"] for k in self.index.rows("SELECT key, title FROM docs WHERE kind='note'")}
            return {**self._brief(r, self._replaced()), "body": r["body"], "raw": r["raw"], "version": r["sha"], "links": links, "titles": {k: titles[k] for k in {*(b[0] for b in back), *(li["key"] for li in links if li["key"])}},
                    "linked_from": [b[0] for b in back], "history": self.trail(key)}

    def search(self, query, limit=20, archive=False):
        self.sync()
        with self.index.lock:
            hits = self.index.search(query, "old" if archive else "note", limit)
            if archive:
                return [{**h, "key": h["key"][4:]} for h in hits]
            replaced = self._replaced()
        for h in hits:
            h.update(replaced_by=replaced.get(h["key"]), tags=h.pop("extra")["tags"])
        return sorted(hits, key=lambda h: bool(h["replaced_by"]))        # a replaced note never comes before a current one

    # ---- the two index pages ----
    def page(self, name):
        """FRONT_DOOR or MEMORY, without the marks around our part."""
        self.sync()
        return MARK.sub(lambda m: m.group(2), self._page_text(name + ".md")).strip() + "\n"

    def front_door(self):
        """What every model reads first."""
        return self.page("FRONT_DOOR")

    def _page_text(self, name):
        try:
            return (self.root / name).read_bytes().decode("utf-8", "replace")
        except FileNotFoundError:
            return ""

    def _pages(self):
        replaced = self._replaced()
        rows = [self._brief(r, replaced) for r in self.index.rows("SELECT key, title, descr, type, extra, stamp FROM docs WHERE kind='note' ORDER BY title COLLATE NOCASE, key")]
        short = lambda s: re.sub(r"\s+", " ", s)                          # noqa: E731
        line = lambda n: "- [[%s]]%s%s" % (n["key"], ": " + short(n["description"]) if n["description"] else "", " (replaced by [[%s]])" % n["replaced_by"] if n["replaced_by"] else "")            # noqa: E731
        live = [n for n in rows if not n["replaced_by"]]
        kinds = sorted({n["type"] for n in rows}, key=lambda t: (ORDER.index(t) if t in ORDER else len(ORDER), t))
        door = ["# Front door", "", "Read this first. Every model that works here shares these notes. A name in double brackets is a note you can open."]
        for t in ("rule", "now"):
            some = [n for n in live if n["type"] == t]
            if some:
                door += ["", "## " + NAMES[t], ""] + [line(n) for n in some]
        rest = sorted((n for n in live if n["type"] not in ("rule", "now")), key=lambda n: n["updated"], reverse=True)
        if rest:
            door += ["", "## Changed lately", ""] + [line(n) for n in rest[:8]] + ["", "%d note%s in all, listed in [[MEMORY]]. Search before you say you don't know." % (len(rows), "" if len(rows) == 1 else "s")]
        if not rows:
            door += ["", "The vault is empty."]
        memory = ["# Memory", "", "Every note, one line each."]
        for t in kinds:
            memory += ["", "## " + NAMES.get(t, t.capitalize()), ""] + [line(n) for n in rows if n["type"] == t]
        for name, lines in zip(PAGES, (door, memory)):
            self._page(name, "\n".join(lines) + "\n")

    def _page(self, name, block):
        path, block = self.root / name, block.replace("<!--", "<!- -")
        had = self._page_text(name)
        new = (OPEN % sha(block.encode())) + "\n" + block + "<!-- /spark-cortex -->\n"
        m = MARK.search(had)
        if m and m.group(2) == block:
            return
        if had and (not m or sha(m.group(2).encode()) != m.group(1)):    # your own file, or somebody typed inside our part
            self._keep(name[:-3], path.read_bytes(), "changed", "Spark Cortex", "the index page had text of its own")
        files.replace(path, (had[:m.start()] + new + had[m.end():] if m else (had.rstrip("\n") + "\n\n" if had.strip() else "") + new).encode())

    # ---- writing ----
    def _path(self, key):
        r = self._walk().get(key)
        if not r:
            raise Problem("There is no note called %s" % key, 404)
        return r[0]

    def _changed(self, key, path, raw):
        st = path.stat()
        self._index(key, raw, st.st_mtime_ns, st.st_size)
        self.index.bump()
        self._pages()

    def _writing(self):
        self.sync()
        return self.alone

    def add(self, title, text, by=YOU, type="note", tags=(), description="", replaces=None):
        """A new note. An existing one with the same name is never touched."""
        title, text, description = clean(re.sub(r"\s+", " ", title or "").strip()), clean(text or ""), clean(description or "")
        if not title:
            raise Problem("A note needs a title")
        key, body = notes.slug(title), text.replace("\r\n", "\n").strip("\n") + "\n"
        when = files.now()
        old = self.find(replaces) if replaces else None
        raw = notes.change(body if re.match(r"#\s", body) else "# %s\n\n%s" % (title, body),
                           {"description": re.sub(r"\s+", " ", description).strip() or None, "type": (type or "note").strip().lower(), "tags": list(tags) or None, "replaces": [old] if old else None, "by": by, "created": when, "updated": when}).encode()
        with self._writing(), self.index.together():
            path = self.root / (key + ".md")
            try:
                if any(k.lower().rsplit("/", 1)[-1] == key for k in self._walk()):
                    raise FileExistsError
                files.create(path, raw)
            except FileExistsError:
                raise Problem("There is already a note called %s. Open it and change it instead, or pick another title" % key, 409) from None
            self._note_down(key, "added", by)
            self._changed(key, path, raw)
        return key

    def write(self, name, raw, by=YOU, version=None, did="changed", why=""):
        """The whole text of a note, properties and all. `version` is the one you read."""
        with self._writing(), self.index.together():
            key = self.find(name)
            path = self._path(key)
            now = path.read_bytes()
            if not version:
                raise Problem("Read the note first and send its version along, so nobody's change gets lost")
            if sha(now) != version:
                raise Problem("%s was changed by somebody else in the meantime. Read it again, then make your change" % key, 409)
            try:
                now.decode()
            except UnicodeDecodeError:
                raise Problem("%s isn't UTF-8 text, so changing it here would damage it. Save it as UTF-8 in your editor first" % key) from None
            raw = clean(raw)
            if raw.encode() == now:
                return key
            new = notes.change(raw, {"updated": files.now(), "by": by}).encode()
            self._keep(key, now, did, by, why)
            files.replace(path, new)
            self._changed(key, path, new)
        return key

    def edit(self, name, by=YOU, version=None, text=None, **values):
        """Change the text below the properties, some properties, or both."""
        c = self.card(name)
        lines, body = notes.split(c["raw"])
        if text is not None:
            body = text.replace("\r\n", "\n").strip("\n") + "\n"
            body = body if re.match(r"#\s", body) or not re.match(r"\s*#\s", c["body"]) else "# %s\n\n%s" % (c["title"], body)       # an agent that sends only the text keeps the title
        head = "---\n%s---\n" % "".join(lines).replace("\r\n", "\n") if lines else ""
        return self.write(c["key"], notes.change(head + body, {k: v for k, v in values.items() if v is not None}), by, version)

    def retire(self, name, by=YOU, why="", version=None):
        """Out of the way, not gone: the file moves to _archive."""
        with self._writing(), self.index.together():
            key = self.find(name)
            path = self._path(key)
            raw = path.read_bytes()
            if version and sha(raw) != version:
                raise Problem("%s was changed by somebody else in the meantime. Read it again first" % key, 409)
            kept = self._copy_name(key)
            os.rename(path, self.old / kept)
            self._note_down(key, "retired", by, kept, why)
            self._index_copy(kept)
            self.index.drop(key)
            self.index.bump()
            self._pages()
        return kept

    def restore(self, kept, by=YOU):
        """Bring an archived copy back. The version it replaces goes to the archive, so this can be undone as well."""
        with self._writing(), self.index.together():
            c = self.kept(kept)
            key, raw = c["note"], (self.old / kept).read_bytes()
            if key + ".md" in PAGES:
                raise Problem("The app writes %s itself. Copy what you need out of the archive" % key)
            if c["today"] is not None:
                path = self._path(key)
                now = path.read_bytes()
                if now == raw:
                    raise Problem("That is how the note is right now", 409)
                self._keep(key, now, "restored", by, "back to " + kept)
                files.replace(path, raw)
            else:
                path = (self.root / (key + ".md")).resolve()
                if not path.is_relative_to(self.root.resolve()) or path.is_relative_to(self.old.resolve()):
                    raise Problem("That copy has no place in the vault to go back to")
                path.parent.mkdir(parents=True, exist_ok=True)
                try:
                    files.create(path, raw)
                except FileExistsError:
                    raise Problem("There is already a file called %s" % path.name, 409) from None
                self._note_down(key, "restored", by, None, "from " + kept)
            self._changed(key, path, raw)
        return key
