"""The brain itself: the vault, the sessions and the models, tied together. The page, the MCP server and the command line all use this."""
import threading
from pathlib import Path

from . import Problem, config, handoff, models, safe, tools
from .sessions import MAIN, Sessions
from .vault import YOU, Vault


class Cortex:
    def __init__(self, folder, demo=False, vault=None):
        """folder: ~/.spark-os. The settings are cortex.yaml in it, everything else is in cortex/. demo: True, or "dense" for the big one."""
        self.folder, self.demo, self.dense, self.lock = Path(folder), bool(demo), demo == "dense", threading.RLock()
        self.file, self.data, self.asked_vault = self.folder / "cortex.yaml", self.folder / "cortex", vault
        if demo:
            from . import demo as show
            self.settings, self.actor = {"vault": "", "models": show.MODELS}, show.Actor(self)
            show.fill(self.data, self.dense)
        else:
            self.settings = config.check(config.read(self.file))
        self.vault, self.sessions = Vault(self.vault_folder(self.settings), self.data), Sessions(self.data)
        self.busy, self.trouble, self.work = {}, {}, []

    def vault_folder(self, settings):
        return Path(self.asked_vault or settings["vault"] or self.data / "vault").expanduser().absolute()

    def close(self):
        for t in self.work:
            t.join(2)
        self.vault.close()
        self.sessions.close()

    # ---- the conversation ----
    def model(self, name):
        for m in self.settings["models"]:
            if m["name"] == name:
                return m
        raise Problem("There is no model called %s. Add it in Setup" % name if name else "Pick a model first", 404)

    def pack(self, session=MAIN, size=None, name="the next model"):
        session = self.sessions.need(session)
        return handoff.pack(self.vault, self.sessions, session, size or config.CONTEXT, name)

    def last_model(self, session):
        """Who is answering in this session: the last one that did, or that was switched to."""
        before = None
        while True:
            some = self.sessions.turns(session, before, 50)
            for t in reversed(some):
                if t["who"] in ("agent", "switch"):
                    return t["by"]
            if not some:
                return None
            before = some[0]["n"]

    def say(self, session, text, model):
        """Your message is saved before the model is even asked. The answer comes later: look at `busy`."""
        m, session = self.model(model), self.sessions.need(session)
        with self.lock:
            if session in self.busy:
                raise Problem("%s is still answering" % self.busy[session], 409)
            if not isinstance(text, str) or not text.strip():
                raise Problem("There is nothing to send: the text is empty")
            had = self.last_model(session)
            if had and had != m["name"]:
                self.sessions.add(session, "switch", "%s took over from %s" % (m["name"], had), m["name"])
            n = self.sessions.add(session, "you", text, YOU)
            self._ask(session, m)
        return n

    def again(self, session, model):
        """Ask once more after a model didn't answer."""
        m, session = self.model(model), self.sessions.need(session)
        with self.lock:
            last = self.sessions.turns(session, limit=1)
            if session in self.busy or not last or last[0]["who"] == "agent":
                raise Problem("There is nothing waiting for an answer", 409)
            self._ask(session, m)

    def _ask(self, session, m):
        self.busy[session] = m["name"]
        self.trouble.pop(session, None)
        t = threading.Thread(target=self._answer, args=(session, m), daemon=True)
        self.work = [w for w in self.work if w.is_alive()] + [t]
        t.start()

    def _answer(self, session, m):
        try:
            p = self.pack(session, m.get("context_tokens"), m["name"])
            used = list(p["notes"])

            def use(name, args):
                got = tools.call(self, m["name"], name, args)
                if name in ("card", "change_note") and isinstance(args.get("name"), str):
                    used.append(self.vault.find(args["name"]))
                if name == "save_note":
                    used.append(self.vault.find(got[len("Saved as "):-1]))
                return got
            talk = handoff.messages(p)
            text = self.actor.answer(m, talk, use) if self.demo else models.answer(m, talk, use)
            self.sessions.add(session, "agent", text, m["name"], dict.fromkeys(used))
        except Problem as e:
            self.trouble[session] = "%s didn't answer: %s" % (m["name"], e)
        except Exception as e:                                       # a bug must show up on the page, not leave "is thinking" there forever
            self.trouble[session] = "%s didn't answer: %s: %s" % (m["name"], type(e).__name__, e)
        finally:
            with self.lock:
                self.busy.pop(session, None)

    # ---- settings ----
    def save(self, given, vault):
        """From the Setup page. It can add models on your own network. Cloud models are added by hand in the file, so no click can start sending your notes away."""
        if self.demo:
            raise Problem("This is the demo, so nothing is saved. Start without --demo")
        if not isinstance(given, list) or not all(isinstance(m, dict) for m in given) or not isinstance(vault, str):
            raise Problem("expected models and a vault folder")
        with self.lock:
            raw = config.read(self.file)
            had = {m["name"]: m for m in raw.get("models") or []}
            new = []
            for m in given:
                was = had.get(m.get("was") or m.get("name"), {})
                if was.get("cloud"):
                    new.append(was)
                    continue
                if m.get("cloud"):
                    raise Problem("A cloud model is added by hand in %s" % self.file.name)
                new.append({**was, "name": m.get("name"), "url": m.get("url"), "model": m.get("model"), "context_tokens": m.get("context_tokens") or None})
            c = {**raw, "vault": vault.strip(), "models": [{k: v for k, v in m.items() if v is not None} for m in new]}
            try:
                good = config.check(c)
            except config.ConfigError as e:
                raise Problem(str(e)) from None
            for m in good["models"]:
                if not m["cloud"]:
                    u, port = safe.split(m["url"])
                    try:
                        safe.look_up(u.hostname, port)
                    except safe.NotLocal:
                        raise
                    except safe.NoAnswer:
                        pass                                        # that computer may just be off
            if self.vault_folder(good) != self.vault.root:
                if self.busy:
                    raise Problem("Wait until the model has answered, then change the vault", 409)
                try:
                    other = Vault(self.vault_folder(good), self.data)
                except OSError as e:
                    raise Problem("Can't use that folder (%s)" % (e.strerror or e)) from None
                self.vault = other                                  # the old one stays open for a request that is still using it
            config.save(self.file, c)
            self.settings = good
