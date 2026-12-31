"""python3 -m spark_cortex            open http://localhost:8338
python3 -m spark_cortex --demo     a made-up workshop to look around in, nothing needed
python3 -m spark_cortex --dense-demo   the same with a whole homelab around it: 180 linked memories
python3 -m spark_cortex --lan      also usable from your phone and other screens at home, with a key

For agents and scripts:
python3 -m spark_cortex mcp                   the MCP server, started by your agent
python3 -m spark_cortex front-door            what every model reads first
python3 -m spark_cortex search bed leveling   search the notes
python3 -m spark_cortex card level-the-bed    one note
python3 -m spark_cortex recall pump           search the old conversations
python3 -m spark_cortex handoff               what the next model gets to read"""
import argparse
import os
import signal
import sys
import tempfile
from pathlib import Path

from . import Problem, config, graph, models, tools, web
from .core import Cortex
from .mcp import Server
from .sessions import MAIN

ROOT = Path(__file__).resolve().parents[1]
COMMANDS = {"front-door": ("front_door", None), "search": ("search", "query"), "card": ("card", "name"), "recall": ("recall", "query"), "handoff": ("handoff", None), "sessions": ("sessions", None)}


class Page:
    """What the page asks for. On the page you are you: rules can be changed here."""

    def __init__(self, cortex):
        self.c = cortex

    def build(self):
        site = web.App("Spark Cortex", Path(__file__).resolve().parent / "web")
        for method, path in (("GET", "state"), ("GET", "notes"), ("GET", "front_door"), ("GET", "card"), ("GET", "search"), ("GET", "recall"), ("GET", "session"), ("GET", "handoff"), ("GET", "archive"), ("GET", "kept"), ("GET", "setup"), ("GET", "graph"), ("GET", "note"),
                             ("POST", "add"), ("POST", "write"), ("POST", "retire"), ("POST", "restore"), ("POST", "create"), ("POST", "say"), ("POST", "again"), ("POST", "find"), ("POST", "save"), ("POST", "tool")):
            site.route(method, "/api/" + path, getattr(self, path))
        return site

    @staticmethod
    def number(r, name, usual):
        v = r.arg(name)
        if v is None:
            return usual
        if not v.isdecimal() or not 0 < int(v) < 2 ** 63:
            raise Problem("%s should be a whole number" % name)
        return int(v)

    @staticmethod
    def text(r, name, usual=None):
        v = r.body.get(name, usual)
        if not isinstance(v, str):
            raise Problem("%s should be text" % name)
        return v

    def state(self, r):
        c = self.c
        c.vault.sync()
        return {"demo": c.demo, "dense": c.dense, "sessions": c.sessions.list(), "models": [{"name": m["name"], "cloud": m["cloud"]} for m in c.settings["models"]], "busy": dict(c.busy), "trouble": dict(c.trouble),
                "rev": "%s.%s.%s" % (c.vault.root.name, c.vault.index.state("rev"), c.sessions.index.state("rev"))}


    def graph(self, r):
        payload, _ = self.galaxy(r)
        return {**payload, "example": self.example(r), "demo": self.c.demo}

    def example(self, r):
        """?galaxy=full shows the made-up homelab, ?galaxy=mine your own notes. Without a wish the small demo shows the homelab, everybody else their own."""
        wish = r.arg("galaxy") or ("full" if self.c.demo and not self.c.dense else "mine")
        if wish not in ("full", "mine"):
            raise Problem("galaxy is full or mine")
        return wish == "full" and not self.c.dense            # with --dense-demo your own notes are the homelab

    def galaxy(self, r):
        return graph.example() if self.example(r) else graph.current(self.c)

    def note(self, r):
        nid = r.arg("id", "")
        _, items = self.galaxy(r)
        it = items.get(nid)
        if not it:
            raise Problem("note not found", 404)
        return {"id": it["id"], "title": it["title"], "desc": it["desc"], "excerpt": it["excerpt"], "mtime": it["mtime"], "size": it["size"]}

    def notes(self, r):
        return {"notes": self.c.vault.list()}

    def front_door(self, r):
        return {"text": self.c.vault.front_door()}

    def card(self, r):
        return self.c.vault.card(r.arg("name", ""))

    def search(self, r):
        q, n = r.arg("q", ""), self.number(r, "limit", 30)
        return {"notes": self.c.vault.search(q, n), "said": self.c.sessions.recall(q, n), "old": self.c.vault.search(q, n, archive=True)}

    def recall(self, r):
        return {"said": self.c.sessions.recall(r.arg("q", ""), self.number(r, "limit", 30), r.arg("session"))}

    def session(self, r):
        id, before = r.arg("id", MAIN), self.number(r, "before", None)
        at = self.number(r, "at", None)
        turns = self.c.sessions.turns(id, before if at is None else at + 100)
        return {"id": id, "turns": turns, "more": bool(turns) and turns[0]["n"] > 1}

    def handoff(self, r):
        name = r.arg("model")
        m = self.c.model(name) if name else {}
        p = self.c.pack(r.arg("session", MAIN), self.number(r, "tokens", m.get("context_tokens")), name or "the next model")
        return {k: v for k, v in p.items() if k != "turns"}

    def archive(self, r):
        return {"trail": self.c.vault.trail()}

    def kept(self, r):
        return self.c.vault.kept(r.arg("name", ""))

    def setup(self, r):
        c, me = self.c, ["/path/to/python3", "/path/to/spark-cortex"] if self.c.demo else [sys.executable, str(ROOT)]
        extra = [] if c.demo or c.folder == Path("~/.spark-os").expanduser() else ["--folder", str(c.folder)]
        return {"file": "~/.spark-os/cortex.yaml" if c.demo else str(c.file), "vault": "" if c.demo else c.settings["vault"], "folder": "a temporary folder" if c.demo else str(c.vault.root), "models": [{**m, "was": m["name"]} for m in c.settings["models"]], "context": config.CONTEXT,
                "mcp": {"mcpServers": {"spark-cortex": {"command": me[0], "args": ["-m", "spark_cortex", "mcp", *extra], "env": {"PYTHONPATH": me[1]}}}}}

    def add(self, r):
        tags = r.body.get("tags") or []
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise Problem("tags should be a list of texts")
        return {"key": self.c.vault.add(self.text(r, "title"), self.text(r, "text", ""), type=self.text(r, "type", "note"), tags=tags, description=self.text(r, "description", ""))}

    def write(self, r):
        return {"key": self.c.vault.write(self.text(r, "name"), self.text(r, "raw"), version=self.text(r, "version", ""))}

    def retire(self, r):
        return {"kept": self.c.vault.retire(self.text(r, "name"), why=self.text(r, "why", ""), version=self.text(r, "version", "") or None)}

    def restore(self, r):
        return {"key": self.c.vault.restore(self.text(r, "kept"))}

    def create(self, r):
        return {"id": self.c.sessions.create(self.text(r, "title"))}

    def say(self, r):
        return {"n": self.c.say(self.text(r, "session", MAIN), self.text(r, "text"), self.text(r, "model", ""))}

    def again(self, r):
        self.c.again(self.text(r, "session", MAIN), self.text(r, "model", ""))
        return {}

    def find(self, r):
        if self.c.demo:
            return {"found": []}
        return {"found": models.find(self.text(r, "url", "").strip())}

    def save(self, r):
        self.c.save(r.body.get("models"), r.body.get("vault", ""))
        return {}

    def tool(self, r):
        """The same tools as over MCP, for agents that would rather use HTTP. They sign with their own name and get an agent's rights."""
        by = " ".join(self.text(r, "by").split())
        if not by or by.lower() in config.RESERVED:
            raise Problem("by should be the agent's own name")
        return {"text": tools.call(self.c, by, self.text(r, "tool"), r.body.get("args"))}


def arguments(argv):
    p = web.add_arguments(argparse.ArgumentParser(prog="python3 -m spark_cortex", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter), 8338)
    p.add_argument("command", nargs="?", choices=["serve", "mcp", *COMMANDS], default="serve", metavar="command")
    p.add_argument("words", nargs="*")
    p.add_argument("--demo", action="store_true", help="a made-up workshop with pretend models; your own notes are not touched")
    p.add_argument("--dense-demo", action="store_true", help="the demo with a whole made-up homelab in it: 180 memories")
    p.add_argument("--vault", help="the folder with your notes, for example an Obsidian vault (default ~/.spark-os/cortex/vault)")
    p.add_argument("--folder", default=os.environ.get("SPARK_OS_FOLDER") or "~/.spark-os", help="where cortex.yaml and the conversations live (default ~/.spark-os)")
    p.add_argument("--as", dest="name", help="mcp: the name this agent signs its notes with")
    return p.parse_intermixed_args(argv)


def main(argv=None):
    if sys.version_info < (3, 9):
        raise SystemExit("Spark Cortex needs Python 3.9 or newer")
    args = arguments(argv)
    args.demo = "dense" if args.dense_demo else args.demo
    if args.command == "serve" and args.port and web.taken(args.port):
        web.start(web.App("Spark Cortex", "."), args, "")            # says so in one line and stops, before anything is opened
    if threading_main():
        signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))         # so the demo's temporary folder is cleared away on a normal stop too
    with tempfile.TemporaryDirectory(prefix="spark-cortex-demo-") if args.demo else NoFolder() as tmp:
        folder = Path(tmp) if args.demo else Path(args.folder).expanduser().absolute()
        try:
            cortex = Cortex(folder, args.demo, None if args.demo else args.vault)
        except config.ConfigError as e:
            raise SystemExit("There is a mistake in cortex.yaml. %s" % e) from None
        except Problem as e:
            raise SystemExit(str(e)) from None
        except OSError as e:
            raise SystemExit("Can't use %s (%s)" % (e.filename or folder, e.strerror or e)) from None
        try:
            run(cortex, args, folder)
        finally:
            cortex.close()


def run(cortex, args, folder):
    if args.command == "mcp":
        name = " ".join((args.name or "").split())
        if name.lower() in config.RESERVED:
            raise SystemExit("--as should be the agent's own name")
        try:
            Server(cortex, name or None).run(sys.stdin.buffer, sys.stdout.buffer)
        except (KeyboardInterrupt, BrokenPipeError):
            pass
    elif args.command in COMMANDS:
        tool, takes = COMMANDS[args.command]
        try:
            print(tools.call(cortex, "You", tool, {takes: " ".join(args.words)} if takes else {}))
        except Problem as e:
            raise SystemExit(str(e)) from None
    else:
        srv = web.start(Page(cortex).build(), args, folder / "cortex")
        if args.demo:
            print("This is the demo: the workshop and the models are made up, and it is all gone when you stop it. Leave out --demo to start your own.", flush=True)
        web.serve(srv)


def threading_main():
    import threading
    return threading.current_thread() is threading.main_thread()


class NoFolder:
    def __enter__(self):
        return None

    def __exit__(self, *a):
        pass


if __name__ == "__main__":
    main()
