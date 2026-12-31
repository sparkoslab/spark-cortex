"""The search index: SQLite with FTS5, which comes with Python. It is only a helper. Delete it and it is built again from your files.

Two ways of looking, joined into one list:
- words:  whole words and their endings (print, prints, printing), best match first (BM25)
- pieces: parts of words and near misses (prnter finds printer), from an index of three-letter pieces
It compares letters, not meaning: "car" doesn't find "vehicle"."""
import json
import os
import re
import sqlite3
import threading
from functools import lru_cache
from pathlib import Path

from . import Problem

VERSION = 1
TABLES = """
CREATE TABLE docs (id INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, grp TEXT, n INTEGER, title TEXT, descr TEXT, tags TEXT, body TEXT,
                   type TEXT, extra TEXT, stamp INTEGER, size INTEGER, sha TEXT, raw TEXT, outside_at REAL);
CREATE INDEX docs_kind ON docs (kind, grp, n);
CREATE TABLE links (src TEXT NOT NULL, target TEXT NOT NULL);
CREATE INDEX links_src ON links (src); CREATE INDEX links_target ON links (target);
CREATE TABLE state (name TEXT PRIMARY KEY, value TEXT);
"""
COLS = "title, descr, tags, body"
STOP = set("a an and are as at be but by can could did do does for from had has have how i if in into is it its me my no not of on or our should so than that the their them then there these they this to was we were what when where which who why will with would you your".split())


def _fts(name, tokenizer):
    new, old = ", ".join("new." + c for c in COLS.split(", ")), ", ".join("old." + c for c in COLS.split(", "))
    put = "INSERT INTO %s(rowid, %s) VALUES (new.id, %s);" % (name, COLS, new)
    out = "INSERT INTO %s(%s, rowid, %s) VALUES ('delete', old.id, %s);" % (name, name, COLS, old)
    return ("CREATE VIRTUAL TABLE %s USING fts5(%s, content='docs', content_rowid='id', tokenize='%s');" % (name, COLS, tokenizer)
            + "CREATE TRIGGER %s_i AFTER INSERT ON docs BEGIN %s END;" % (name, put) + "CREATE TRIGGER %s_d AFTER DELETE ON docs BEGIN %s END;" % (name, out)
            + "CREATE TRIGGER %s_u AFTER UPDATE OF %s ON docs BEGIN %s %s END;" % (name, COLS, out, put))


@lru_cache(100_000)
def pieces(word):
    w = "  %s " % word
    return frozenset(w[i:i + 3] for i in range(len(w) - 2))


def likeness(a, b):
    a, b = pieces(a), pieces(b)
    return 2 * len(a & b) / (len(a) + len(b))


class Index:
    def __init__(self, path):
        self.path, self.lock = Path(path), threading.RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._open()
        except sqlite3.DatabaseError as e:
            if isinstance(e, sqlite3.OperationalError):
                raise Problem("Python's SQLite can't do this here: %s" % e) from None
            for end in ("", "-wal", "-shm"):                # damaged. Put it aside and build a new one from the files
                p = Path(str(self.path) + end)
                if p.exists():
                    os.replace(p, str(p) + ".broken")
            self._open()

    def _open(self):
        if not self.path.exists():
            os.close(os.open(self.path, os.O_WRONLY | os.O_CREAT, 0o600))
        self.db = sqlite3.connect(str(self.path), check_same_thread=False, timeout=30, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=NORMAL")
            self.db.execute("BEGIN IMMEDIATE")
            if not self.db.execute("PRAGMA user_version").fetchone()[0]:
                for one in re.findall(r"CREATE .*?;(?=\s|$)", TABLES, re.S):
                    self.db.execute(one)
                self._each(_fts("words", "porter unicode61 remove_diacritics 2"))
                try:
                    self._each(_fts("bits", "trigram"))
                    self.set("bits", "1")
                except sqlite3.OperationalError:            # SQLite before 3.34 has no trigram index: whole words only
                    pass
                self.db.execute("PRAGMA user_version=%d" % VERSION)
            self.db.execute("COMMIT")
        except BaseException:
            self.db.close()
            raise
        self.bits = self.state("bits") == "1"

    def _each(self, script):
        for one in re.findall(r"CREATE VIRTUAL.*?;|CREATE TRIGGER.*?END;", script):
            self.db.execute(one)

    def close(self):
        with self.lock:
            self.db.close()

    # ---- small helpers ----
    def rows(self, sql, *args):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def one(self, sql, *args):
        got = self.rows(sql, *args)
        return got[0] if got else None

    def state(self, name, default=None):
        r = self.one("SELECT value FROM state WHERE name=?", name)
        return r[0] if r else default

    def set(self, name, value):
        with self.lock:
            self.db.execute("INSERT INTO state VALUES (?, ?) ON CONFLICT(name) DO UPDATE SET value=excluded.value", (name, str(value)))

    def bump(self):
        self.set("rev", int(self.state("rev", 0)) + 1)

    def put(self, key, kind, links=(), **f):
        if "extra" in f:
            f["extra"] = json.dumps(f["extra"], ensure_ascii=False)
        f = {**f, "key": key, "kind": kind}
        with self.lock:
            self.db.execute("INSERT INTO docs (%s) VALUES (%s) ON CONFLICT(key) DO UPDATE SET %s" % (", ".join(f), ", ".join("?" * len(f)), ", ".join("%s=excluded.%s" % (k, k) for k in f)), tuple(f.values()))
            self.db.execute("DELETE FROM links WHERE src=?", (key,))
            self.db.executemany("INSERT INTO links VALUES (?, ?)", [(key, x.lower()) for x in links])

    def drop(self, key):
        with self.lock:
            self.db.execute("DELETE FROM docs WHERE key=?", (key,))
            self.db.execute("DELETE FROM links WHERE src=?", (key,))

    def together(self):
        """with index.together(): all or nothing, and much faster for many."""
        return _Together(self)

    # ---- searching ----
    def search(self, query, kind, limit=20, grp=None):
        terms = list(dict.fromkeys(re.findall(r"\w+", re.sub(r"(?<=\w)['\u2019](?:s|t|re|ve|ll|d|m)\b", "", (query or "").lower()))))        # what's, can't
        terms = [t for t in terms if t not in STOP] or terms
        if not terms:
            return []
        limit = max(1, int(limit))
        with self.lock:
            words = self._match("words", " OR ".join('"%s"%s' % (t, "*" if len(t) > 2 else "") for t in terms), kind, grp, limit * 3)
            parts = self._pieces(terms, kind, grp, limit * 3)
            score, how = {}, {}
            for weight, rows in ((2, words), (1, [r for r, _ in parts])):       # reciprocal rank fusion: being high in either list counts
                for i, r in enumerate(rows):
                    score[r["id"]] = score.get(r["id"], 0) + weight / (60 + i)
            for r, w in parts:
                how[r["id"]] = w
            for r in words:
                how[r["id"]] = ""
            rows = {r["id"]: r for r in [r for r, _ in parts] + words}
            best = sorted(score, key=lambda i: (-score[i], i))[:limit]
            return [self._hit(rows[i], how[i]) for i in best]

    def _match(self, table, expr, kind, grp, limit):
        return self.rows("""SELECT docs.*, %s AS bit FROM %s JOIN docs ON docs.id = %s.rowid WHERE %s MATCH ? AND docs.kind = ? AND (? IS NULL OR docs.grp = ?)
                            ORDER BY bm25(%s, 8, 4, 4, 1), docs.id LIMIT ?""" % ("snippet(words, 3, char(2), char(3), ' ... ', 24)" if table == "words" else "''", table, table, table, table), expr, kind, grp, grp, limit)

    def _pieces(self, terms, kind, grp, limit):
        """[(row, the word that came close)], best first. A piece that few texts have counts for more than one that is everywhere."""
        found, score = {}, {}
        for t in terms:
            if len(t) < 3 or not self.bits:
                if t.isascii() and self.bits:
                    continue
                like = "%" + re.sub(r"([%_\\])", r"\\\1", t) + "%"             # two characters are a whole word in Chinese or Japanese
                rows = self.rows("SELECT docs.*, '' AS bit FROM docs WHERE kind=? AND (? IS NULL OR grp=?) AND (title LIKE ? ESCAPE '\\' OR body LIKE ? ESCAPE '\\') LIMIT ?", kind, grp, grp, like, like, limit)
            else:
                rows = self._match("bits", '"%s"' % t, kind, grp, limit)
            near = [(r, t) for r in rows]
            if not near and self.bits and len(t) > 3:                         # no such word anywhere: look for ones that are spelled almost the same
                rows = self._match("bits", " OR ".join('"%s"' % t[i:i + 3] for i in range(len(t) - 2)), kind, grp, 200)     # 200 best guesses; each is then compared word by word
                for r in rows:
                    all_words = set(re.findall(r"\w+", " ".join((r["title"] or "", r["descr"] or "", r["tags"] or "", r["body"] or "")).lower()))
                    like, w = max(((likeness(t, w), w) for w in all_words if abs(len(w) - len(t)) <= 1 + len(t) // 4), default=(0, ""))
                    if like >= .55:                                          # a swapped, missing or wrong letter stays above this; unrelated words fall below
                        near.append((like, r, w))
                near = [(r, w) for _, r, w in sorted(near, key=lambda x: -x[0])]
            for i, (r, w) in enumerate(near):
                found.setdefault(r["id"], (r, w))
                score[r["id"]] = score.get(r["id"], 0) + 1 / len(near) - i * 1e-9        # the tiny part keeps the order within one word
        return [found[i] for i in sorted(found, key=lambda i: (-score[i], i))]

    @staticmethod
    def _hit(r, near):
        bit = r["bit"]
        if near or not bit:
            body = r["body"] or ""
            at = body.lower().find(near) if near else -1
            a = max(0, at - 70)
            bit = body[a:a + 180] if at < 0 else ("... " if a else "") + body[a:at] + "\2" + body[at:at + len(near)] + "\3" + body[at + len(near):at + len(near) + 90]
        return {"key": r["key"], "title": r["title"], "description": r["descr"], "type": r["type"], "grp": r["grp"], "n": r["n"], "near": near,
                "bit": re.sub(r"\s+", " ", bit).strip(), "extra": json.loads(r["extra"] or "{}")}


class _Together:
    def __init__(self, ix):
        self.ix = ix

    def __enter__(self):
        self.ix.lock.acquire()
        self.inside = self.ix.db.in_transaction
        try:
            if not self.inside:
                self.ix.db.execute("BEGIN IMMEDIATE")
        except BaseException:
            self.ix.lock.release()
            raise

    def __exit__(self, kind, *a):
        try:
            if not self.inside:
                self.ix.db.execute("ROLLBACK" if kind else "COMMIT")
        finally:
            self.ix.lock.release()
