"""The eternal sessions: one text file per conversation, one line of JSON per message, and lines are only ever added at the end.

    {"at": "2026-12-31T12:00:00Z", "who": "you", "by": "You", "text": "..."}
    {"at": "2026-12-31T12:00:09Z", "who": "agent", "by": "Qwen", "text": "...", "used": ["printer"]}

`who` is you, agent, or switch (from here on another model answers). No model owns this file, so the conversation outlives all of them."""
import hashlib
import json
import os
from pathlib import Path

from . import Problem, files, notes
from .index import Index

MAIN = "main"
WHO = ("you", "agent", "switch")


class Sessions:
    def __init__(self, data):
        self.root = files.private_folder(Path(data) / "sessions")
        self.index, self.alone = Index(Path(data) / "sessions.db"), files.Alone(Path(data) / "sessions.lock")
        if not self._path(MAIN).exists():
            with self.alone:
                if not self._path(MAIN).exists():
                    self._line(MAIN, {"session": MAIN, "title": "Main session", "at": files.now()})
        self.sync()

    def close(self):
        self.index.close()

    def _path(self, id):
        if not isinstance(id, str) or notes.slug(id) != id:
            raise Problem("There is no session called %s" % id, 404)
        return self.root / (id + ".jsonl")

    def _line(self, id, entry):
        """One more line at the end, on the disk before we say it is saved."""
        path = self._path(id)
        with open(os.open(path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600), "ab+") as fh:
            fh.seek(0, 2)
            half = b""
            if fh.tell():
                fh.seek(-1, 2)
                half = b"" if fh.read(1) == b"\n" else b"\n"               # the computer went off in the middle of a line: that line stays, ours starts fresh
            fh.write(half + json.dumps(entry, ensure_ascii=False).encode("utf-8", "replace") + b"\n")
            files.flush(fh)

    # ---- keeping up with the files ----
    def sync(self):
        for p in sorted(self.root.glob("*.jsonl")):
            if notes.slug(p.stem) != p.stem:
                continue
            st, was = p.stat(), json.loads(self.index.state("file:" + p.stem) or "{}")
            if (st.st_size, st.st_mtime_ns) != (was.get("size"), was.get("stamp")):
                with self.alone, self.index.together():
                    self._take(p, json.loads(self.index.state("file:" + p.stem) or "{}"))

    def _take(self, p, was):
        """The new lines of one file. Starts over when somebody changed what was already there."""
        with open(p, "rb") as fh:
            st, at, n = os.fstat(fh.fileno()), was.get("at", 0), was.get("n", 0)
            tail = lambda end: (fh.seek(max(0, end - 512)), hashlib.sha256(fh.read(end - max(0, end - 512))).hexdigest())[1]            # noqa: E731
            if at and (st.st_size <= at or tail(at) != was["tail"]):
                self.index.rows("DELETE FROM docs WHERE kind='turn' AND grp=?", p.stem)
                at, n, was = 0, 0, {}
            fh.seek(at)
            title = was.get("title", p.stem)
            for raw in iter(fh.readline, b""):
                if not raw.endswith(b"\n"):
                    break
                at += len(raw)
                try:
                    t = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(t, dict):
                    continue
                if "session" in t:
                    title = str(t.get("title") or title)
                elif t.get("who") in WHO and isinstance(t.get("text"), str):
                    n += 1
                    self.index.put("%s#%d" % (p.stem, n), "turn", grp=p.stem, n=n, title="", descr="", tags="", body=t["text"], type=t["who"],
                                   extra={"by": str(t.get("by") or ""), "at": str(t.get("at") or ""), "used": [str(x) for x in t["used"]] if isinstance(t.get("used"), list) else []})
            self.index.set("file:" + p.stem, json.dumps({"size": st.st_size, "stamp": st.st_mtime_ns, "at": at, "n": n, "title": title, "tail": tail(at)}))
            self.index.bump()

    # ---- reading ----
    @staticmethod
    def _turn(r):
        return {"session": r["grp"], "n": r["n"], "who": r["type"], "text": r["body"], **json.loads(r["extra"])}

    def list(self):
        self.sync()
        out = []
        for r in self.index.rows("SELECT name, value FROM state WHERE name LIKE 'file:%'"):
            id, f = r["name"][5:], json.loads(r["value"])
            if not self._path(id).exists():
                continue
            last = self.index.one("SELECT extra FROM docs WHERE kind='turn' AND grp=? AND n=?", id, f["n"])
            by = [x[0] for x in self.index.rows("SELECT json_extract(extra, '$.by') AS b FROM docs WHERE kind='turn' AND grp=? AND type='agent' GROUP BY b ORDER BY min(n)", id)]
            out.append({"id": id, "title": f["title"], "turns": f["n"], "last": json.loads(last["extra"])["at"] if last else "", "models": by})
        return sorted(sorted(out, key=lambda s: s["last"], reverse=True), key=lambda s: s["id"] != MAIN)

    def need(self, id):
        id = id or MAIN
        if not self._path(id).exists():
            raise Problem("There is no session called %s" % id, 404)
        return id

    def turns(self, id=MAIN, before=None, limit=200):
        """The newest messages, oldest of them first. `before` goes further back."""
        id = self.need(id)
        self.sync()
        rows = self.index.rows("SELECT * FROM docs WHERE kind='turn' AND grp=? AND (? IS NULL OR n < ?) ORDER BY n DESC LIMIT ?", id, before, before, max(1, int(limit)))
        return [self._turn(r) for r in reversed(rows)]

    def around(self, id, n, by=3):
        return [self._turn(r) for r in self.index.rows("SELECT * FROM docs WHERE kind='turn' AND grp=? AND n BETWEEN ? AND ? ORDER BY n", self.need(id), n - by, n + by)]

    def recall(self, query, limit=20, id=None):
        """Messages from any session, whoever wrote them."""
        self.sync()
        id = self.need(id) if id else None
        return [{"session": h["grp"], "n": h["n"], "who": h["type"], "by": h["extra"]["by"], "at": h["extra"]["at"], "bit": h["bit"], "near": h["near"]} for h in self.index.search(query, "turn", limit, id)]

    # ---- writing ----
    def create(self, title):
        title = " ".join((title or "").split())
        if not title:
            raise Problem("A session needs a name")
        with self.alone:
            id, i = notes.slug(title), 2
            while self._path(id).exists():
                id, i = notes.slug("%s %d" % (title[:80], i)), i + 1
            self._line(id, {"session": id, "title": title, "at": files.now()})
        self.sync()
        return id

    def add(self, id, who, text, by, used=(), **more):
        if who not in WHO:
            raise Problem("who is you or agent")
        if not isinstance(text, str) or not text.strip():
            raise Problem("There is nothing to save: the text is empty")
        id = self.need(id)
        with self.alone:
            self._line(id, {"at": files.now(), "who": who, "by": by, "text": text, **({"used": list(used)} if used else {}), **more})
            self.sync()
            return json.loads(self.index.state("file:" + id))["n"]
