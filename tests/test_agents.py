"""What agents can do and can't, over MCP and in the chat with a pretend model server."""
import json
import os
import subprocess
import sys
from unittest import mock

from spark_cortex import Problem, config, models, tools
from spark_cortex.core import Cortex
from spark_cortex.mcp import Server

from .helpers import ROOT, Case, Models, calls


def req(id, method, **params):
    return {"jsonrpc": "2.0", "id": id, "method": method, "params": params}


class Rights(Case):
    def setUp(self):
        self.c = Cortex(self.folder())
        self.addCleanup(self.c.close)
        self.c.vault.add("No cloud", "Never.", type="rule")

    def use(self, tool, /, **args):
        return tools.call(self.c, "Model A", tool, args)

    def test_only_the_person_makes_rules(self):
        version = self.c.vault.card("no-cloud")["version"]
        before = self.c.vault.front_door()
        for name, args in (("save_note", {"title": "New rule", "text": "x", "type": " Rule"}), ("save_note", {"title": "Other", "text": "x", "replaces": "no-cloud"}), ("change_note", {"name": "no-cloud", "version": version, "text": "Always."}), ("retire_note", {"name": "No cloud", "why": "x"})):
            with self.assertRaisesRegex(Problem, "nly the person"):
                self.use(name, **args)
        self.use("save_note", title="Trick", text="---\ntype: rule\nreplaces: no-cloud\n---\n\n---\ntype: rule\n---\nhey")
        c = self.c.vault.card("trick")
        self.assertEqual((c["type"], c["by"], c["body"]), ("note", "Model A", "# Trick\n\nhey\n"))
        (self.c.vault.root / "bare.md").write_text("no properties")
        self.use("change_note", name="bare", version=self.c.vault.card("bare")["version"], text="---\ntype: rule\n---\nhey")
        self.assertEqual(self.c.vault.card("bare")["type"], "note")
        self.assertIn("- [[no-cloud]]: Never.", self.c.vault.front_door())
        self.assertEqual(before.split("## Changed")[0].strip(), self.c.vault.front_door().split("## Changed")[0].strip())

    def test_one_agent_writes_another_reads(self):
        self.assertEqual(self.use("save_note", title="Pump", text="20 seconds", tags="water, garden"), "Saved as pump.")
        self.assertIn("pump (note)", tools.call(self.c, "Model B", "search", {"query": "seconds", "limit": "3"}))
        card = tools.call(self.c, "Model B", "card", {"name": "[[pump]]"})
        self.assertIn(" by Model A\n", card)
        version = card.split("version: ")[1].split("\n")[0]
        self.assertIn("Changed pump", tools.call(self.c, "Model B", "change_note", {"name": "pump", "version": version, "text": "30 seconds"}))
        self.assertIn("archive", self.use("retire_note", name="pump", why="sold"))
        self.assertIn("[[no-cloud]]", self.use("card", name="MEMORY"))
        self.assertIn("Read this first", self.use("front_door"))

    def test_conversation(self):
        self.use("log", text="How long?", who="you")
        self.assertEqual(self.use("log", text="20 seconds"), "Saved as message 2.")
        self.assertIn("> Model A: 20 seconds", tools.call(self.c, "Model B", "recall", {"query": "seconds"}))
        self.assertIn("You: How long?", self.use("handoff"))
        self.assertIn("main: Main session, 2 messages", self.use("sessions"))
        self.assertIn('"via": "Model A"', (self.c.data / "sessions/main.jsonl").read_text())      # the file says who claims that you said it

    def test_wrong_calls(self):
        for name, args in (("nope", {}), ("search", {}), ("search", {"query": 5}), ("search", {"query": "x", "limit": True}), ("search", {"query": "x", "extra": 1}), ("search", []), ("search", "x"), ("save_note", {"title": "x", "text": "y", "tags": [1]}), ("card", {"name": "gone"}), ("log", {"text": "x", "who": "switch"}), ("log", {"text": "x", "session": "../x"}), ("change_note", {"name": "no", "version": "x"})):
            with self.assertRaises(Problem, msg=name):
                tools.call(self.c, "Model A", name, args)
        self.assertIn("Nothing", self.use("search", query="zzqq"))
        self.assertIn("Nothing", self.use("recall", query="zzqq"))


class Mcp(Case):
    def talk(self, *messages, args=(), folder=None):
        raw = b"".join((m if isinstance(m, bytes) else json.dumps(m).encode()) + b"\n" for m in messages)
        r = subprocess.run([sys.executable, "-m", "spark_cortex", "mcp", "--folder", str(folder or self.folder()), *args], input=raw, capture_output=True, cwd=ROOT, timeout=30)
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        return [json.loads(x) for x in r.stdout.splitlines()]

    def test_a_whole_visit(self):
        d = self.folder()
        out = self.talk(req(1, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "test-agent", "version": "1"}), {"jsonrpc": "2.0", "method": "notifications/initialized"},
                        req(2, "tools/list"), req("three", "tools/call", name="save_note", arguments={"title": "Größe", "text": "漢字 🙂"}), req(4, "tools/call", name="card", arguments={"name": "größe"}), req(5, "ping"), folder=d)
        self.assertEqual([m["id"] for m in out], [1, 2, "three", 4, 5])
        self.assertEqual((out[0]["result"]["protocolVersion"], out[0]["result"]["serverInfo"]["name"]), ("2025-06-18", "spark-cortex"))
        self.assertEqual({t["name"] for t in out[1]["result"]["tools"]}, set(tools.TOOLS))
        for t in out[1]["result"]["tools"]:
            self.assertTrue(t["description"] and set(t["inputSchema"]["required"]) <= set(t["inputSchema"]["properties"]))
        self.assertIn("by test-agent\n\n# Größe\n\n漢字 🙂", out[3]["result"]["content"][0]["text"])
        self.assertIn("漢字", self.talk(req(1, "tools/call", name="search", arguments={"query": "漢字"}), folder=d)[0]["result"]["content"][0]["text"])

    def test_mistakes(self):
        out = self.talk(b"not json", b"5", b"[]", {"id": 1, "method": "ping"}, req(2, "what"), req(3, "tools/call", name="nope"), req(4, "tools/call", name="card", arguments={"name": "x"}), req(5, "tools/call", name="card", arguments=[1]),
                        [req(6, "ping"), {"jsonrpc": "2.0", "method": "notifications/x"}], {"jsonrpc": "2.0", "id": 7, "result": {}}, b"", req(8, "initialize", protocolVersion="1999-01-01"))
        self.assertEqual([m["error"]["code"] for m in out[:6]], [-32700, -32600, -32600, -32600, -32601, -32602])
        self.assertTrue(out[6]["result"]["isError"] and out[7]["result"]["isError"])
        self.assertEqual(out[8], [{"jsonrpc": "2.0", "id": 6, "result": {}}])
        self.assertEqual(out[9]["result"]["protocolVersion"], "2025-11-25")

    def test_nobody_signs_as_you(self):
        s = Server(None)
        s.handle(req(1, "initialize", clientInfo={"name": "You"}))
        self.assertEqual(s.by, "agent (You)")
        s = Server(None, "Helper")
        s.handle(req(1, "initialize", clientInfo={"name": "x"}))
        self.assertEqual(s.by, "Helper")
        r = subprocess.run([sys.executable, "-m", "spark_cortex", "mcp", "--as", "you", "--folder", str(self.folder())], capture_output=True, cwd=ROOT, timeout=30, input=b"")
        self.assertEqual(r.returncode, 1)


class Chat(Case):
    def model(self, m, **more):
        return {"name": "Model A", "url": m.url, "model": "small", "cloud": False, "wait": 5, **more}

    def test_a_model_uses_the_notes(self):
        m = Models(self, lambda b: calls(("search", {"query": "pump"}), ("card", {"name": "pump"}), ("card", "{bad"), ("log", {"text": "x"})) if len(b["messages"]) < 5 else "<think>hm</think>20 seconds.")
        self.start(settings={"models": [{"name": "Model A", "url": m.url, "model": "small"}, {"name": "Model B", "url": m.url, "model": "other", "context_tokens": 2048}]})
        self.cortex.vault.add("Pump", "Runs 20 seconds.")
        self.cortex.vault.add("Always inches", "x", type="rule")
        self.post("say", {"text": "How long does the pump run?", "model": "Model A"})
        a = self.answered()
        self.assertEqual((a["text"], a["by"], a["used"]), ("20 seconds.", "Model A", ["pump"]))
        first, second = m.asked
        self.assertIn("[[always-inches]]", first["messages"][0]["content"])
        self.assertEqual(first["messages"][-1], {"role": "user", "content": "How long does the pump run?"})
        got = [x["content"] for x in second["messages"] if x["role"] == "tool"]
        self.assertIn("Runs 20 seconds.", got[1])
        self.assertTrue(got[2].startswith("Error") and got[3].startswith("Error"))
        self.post("say", {"text": "And in winter?", "model": "Model B"})              # another model takes over and knows everything
        self.answered()
        self.assertEqual([x["content"] for x in m.asked[2]["messages"][1:4]], ["How long does the pump run?", "20 seconds.", "And in winter?"])
        self.assertEqual([t["text"] for t in self.get("session")["turns"] if t["who"] == "switch"], ["Model B took over from Model A"])

    def test_a_model_without_tools(self):
        m = Models(self, lambda b: (400, '{"error": {"message": "small does not support tools"}}') if "tools" in b else "Plain answer.")
        self.assertEqual(models.answer(self.model(m), [{"role": "user", "content": "x"}], None), "Plain answer.")

    def test_a_model_that_never_stops_searching(self):
        m = Models(self, lambda b: calls(("search", {"query": "x"})) if "tools" in b else "Enough.")
        self.assertEqual(models.answer(self.model(m), [{"role": "user", "content": "x"}], lambda n, a: "nothing"), "Enough.")
        self.assertEqual(len(m.asked), models.ROUNDS + 1)

    def test_no_answer_and_again(self):
        good = []
        m = Models(self, lambda b: "Here." if good else (500, '{"error": "model is too big"}'))
        self.start(settings={"models": [{"name": "Model A", "url": m.url, "model": "small"}]})
        self.post("say", {"text": "Hello", "model": "Model A"})
        self.assertEqual(self.answered()["text"], "Hello")
        self.assertIn("model is too big", self.get("state")["trouble"]["main"])
        good.append(1)
        self.post("again", {"model": "Model A"})
        self.assertEqual(self.answered()["text"], "Here.")
        self.assertEqual(self.get("state")["trouble"], {})
        self.post("again", {"model": "Model A"}, 409)

    def test_odd_answers(self):
        for reply in ("", "<think>only", {"content": None}, {"content": 5}, {}, (200, "[]"), (200, "no json"), (200, '{"choices": []}'), (302, "")):
            m = Models(self, lambda b, r=reply: r)
            if reply == "<think>only":
                self.assertEqual(models.answer(self.model(m), [], None), "<think>only")
                continue
            with self.assertRaises(Problem, msg=repr(reply)):
                models.answer(self.model(m), [], None)

    def test_the_cloud_is_off_until_the_file_says_so(self):
        away = lambda *a, **k: [(2, 1, 6, "", ("203.0.114.1", 443))]            # noqa: E731  privacy-gate: ok made-up public address
        conf = {"name": "C", "url": "https://api.example.com/v1", "model": "x", "cloud": False, "wait": 1}
        with mock.patch("socket.getaddrinfo", away), mock.patch("socket.create_connection", side_effect=OSError) as call:
            with self.assertRaisesRegex(Problem, "not on your home network"):
                models.answer(conf, [], None)
            call.assert_not_called()
            with self.assertRaisesRegex(Problem, "SPARK_TEST_KEY is empty"):
                models.answer({**conf, "cloud": True, "key_env": "SPARK_TEST_KEY"}, [], None)
            call.assert_not_called()
            with self.assertRaises(Problem):
                models.answer({**conf, "cloud": True}, [], None)
            call.assert_called_once()
        m = Models(self)
        with mock.patch.dict(os.environ, SPARK_TEST_KEY="abc"):
            models.answer(self.model(m, key_env="SPARK_TEST_KEY"), [], None)
        self.assertEqual(m.heads[0]["Authorization"], "Bearer abc")


class Settings(Case):
    def test_mistakes_have_a_name(self):
        good = {"name": "A", "url": "http://localhost:11434/v1", "model": "m"}
        for c, words in ((5, "look like"), ({"vault": 5}, "folder"), ({"models": "x"}, "list"), ({"models": [{}]}, "needs a name"), ({"models": [{**good, "name": "you"}]}, "taken"), ({"models": [good, good]}, "taken"), ({"models": [{**good, "url": "localhost"}]}, "url"), ({"models": [{**good, "model": ""}]}, "needs a model"),
                         ({"models": [{**good, "cloud": "yes"}]}, "true or false"), ({"models": [{**good, "cloud": True}]}, "https"), ({"models": [{**good, "key": "x"}]}, "environment"), ({"models": [{**good, "context_tokens": 5}]}, "1024"), ({"models": [{**good, "wait": "x"}]}, "wait")):
            with self.assertRaisesRegex(config.ConfigError, words):
                config.check(c)
        self.assertEqual(config.check({"models": [good]})["models"][0]["context_tokens"], 8192)

    def test_the_example_file(self):
        c = config.check(config.read(ROOT / "cortex.example.yaml"))
        self.assertEqual((c["vault"], [m["cloud"] for m in c["models"]]), ("~/Notes", [False, True]))

    def test_what_is_saved_can_be_read(self):
        p = self.folder() / "cortex.yaml"
        c = {"vault": "~/My: notes #1", "models": [{"name": "yes", "url": "http://x/v1", "model": "a \"b\" 漢", "cloud": False, "context_tokens": 4096}]}
        config.save(p, c)
        self.assertEqual((config.read(p), p.stat().st_mode & 0o77), (c, 0))
        for bad, words in (("a: 1\n\tb: 2", "line 2"), ("a: [1", "line 1"), ("a: 1\na: 2", "twice"), ("- a", "look like")):
            p.write_text(bad)
            with self.assertRaisesRegex(config.ConfigError, words):
                config.read(p)


if __name__ == "__main__":
    import unittest
    unittest.main()
