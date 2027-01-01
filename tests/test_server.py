"""The server over HTTP: the page's calls, Setup, the locks, the port, the demo and the command line."""
import json
import math
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from unittest import mock

from spark_cortex import config, galaxy, graph, safe

from .helpers import ROOT, Case, Models, free_port, wait


class Demo(Case):
    def test_one_memory_two_models(self):
        self.start(demo=True)
        s = self.get("state")
        self.assertEqual((s["demo"], len(self.get("notes")["notes"]), [m["name"] for m in s["models"]]), (True, 16, ["Local model", "Tiny model"]))
        self.assertEqual(s["sessions"][0]["models"], ["Cloud model", "Local model"])
        self.post("say", {"text": "Remember that the ladder is in the garage.", "model": "Local model"})
        self.assertIn("[[the-ladder-is-in-the-garage]]", self.answered()["text"])
        p = self.get("handoff?model=Tiny%20model")
        self.assertIn("ladder is in the garage", p["text"])
        self.assertEqual((p["left_out"], p["size"]), (0, 4096))
        self.post("say", {"text": "Where's the ladder?", "model": "Tiny model"})
        a = self.answered()
        self.assertEqual((a["by"], "garage" in a["text"]), ("Tiny model", True))
        self.assertEqual(self.get("card?name=the-ladder-is-in-the-garage")["by"], "Local model")
        self.post("say", {"text": "zzqq", "model": "Tiny model"})
        self.assertIn("This is the demo", self.answered()["text"])

    def test_the_demo_touches_nothing(self):
        with mock.patch("socket.create_connection", side_effect=AssertionError("the demo touched the network")):
            self.start(demo=True)
            self.assertEqual(self.post_quietly("find", {"url": ""}), {"found": []})
        self.assertIn("nothing is saved", self.post("save", {"models": [], "vault": ""}, 400)["error"])
        self.assertNotIn(str(Path.home()), json.dumps(self.get("setup")))

    def post_quietly(self, name, body):
        from spark_cortex.web import Request
        return self.site.routes[("POST", "/api/" + name)](Request(None, "", {}, body))

    def test_the_archive_trail(self):
        self.start(demo=True)
        t = self.get("archive")["trail"]
        self.assertEqual([x["note"] for x in t], ["this-week", "cloud-timer", "parts-drawer", "level-the-bed"])
        k = self.get("kept?name=" + t[2]["kept"])
        self.assertIn("nozzles | 5", k["raw"])
        self.assertIn("nozzles | 3", k["today"])
        self.assertEqual(self.post("restore", {"kept": t[1]["kept"]}), {"key": "cloud-timer"})
        got = self.get("search?q=timer")
        self.assertTrue(got["notes"] and got["said"] and got["old"])
        self.assertTrue(self.get("search?q=backups")["notes"][-1]["replaced_by"])


class Galaxy(Case):
    """The made-up homelab with 180 memories, and the 3D map it is drawn from."""

    def test_180_memories_on_six_even_arms(self):
        g, items = graph.example()
        self.assertEqual((len(g["nodes"]), len(g["lobes"])), (180, 6))
        self.assertGreaterEqual(len(g["edges"]), 350)
        arms = Counter(n["l"] for n in g["nodes"])
        self.assertEqual((len(arms), min(arms.values()) >= 25, max(arms.values()) <= 35), (6, True, True), arms)
        self.assertGreater(sum(e[2] == 0 for e in g["edges"]), 250)                                 # most strands are links somebody wrote
        self.assertEqual({n["id"] for n in g["nodes"] if not n["d"]}, set())
        for arm in range(6):                                 # each arm sweeps outward and around, and no two of them share a direction
            at = sorted((n["m"], math.hypot(n["x"], n["z"])) for n in g["nodes"] if n["l"] == arm)
            self.assertLess(at[0][1] + .8, at[-1][1])
        turn = sorted(math.atan2(x["c"][2], x["c"][0]) for x in g["lobes"])
        self.assertTrue(all(abs(b - a - math.tau / 6) < .01 for a, b in zip(turn, turn[1:])), turn)
        self.assertEqual(json.dumps(graph.example()[0]), json.dumps(g))

    def test_every_link_leads_somewhere(self):
        _, items = graph.example()
        for _, _, key, _, _, _, text in galaxy.notes():
            for to in re.findall(r"\[\[([^\]]+)", text):
                self.assertIn(to, items, key)
        for id, (_, turns) in galaxy.talks().items():
            self.assertTrue(set(turns[1][4]) <= set(items), id)

    def test_the_dense_demo_is_a_real_vault(self):
        self.start(demo="dense")
        s, g = self.get("state"), self.get("graph")
        self.assertEqual((s["demo"], s["dense"], len(self.get("notes")["notes"]), len(s["sessions"]), len(self.get("archive")["trail"])), (True, True, 150, 18, 12))
        self.assertEqual((len(g["nodes"]), g["example"]), (180, False))
        self.assertIn("Heat it first", self.get("search?q=level+the+bed")["notes"][0]["description"])
        self.post("add", {"title": "The ladder", "text": "In the garage, next to [[tool-wall]]."})
        g = self.get("graph")                                # the map grows with the vault
        at = {n["id"]: i for i, n in enumerate(g["nodes"])}
        self.assertIn([*sorted((at["the-ladder"], at["tool-wall"])), 0], g["edges"])
        self.post("say", {"text": "How long does the pump run?", "model": "Local model"})
        self.assertIn("20 seconds", self.answered()["text"])

    def test_the_example_never_mixes_with_your_notes(self):
        self.start()
        self.post("add", {"title": "My note", "text": "Mine"})
        mine, full = self.get("graph"), self.get("graph?galaxy=full")
        self.assertEqual((mine["example"], mine["demo"], full["example"], len(full["nodes"])), (False, False, True, 180))
        self.assertIn("my-note", [n["id"] for n in mine["nodes"]])
        self.assertNotIn("my-note", [n["id"] for n in full["nodes"]])
        self.assertEqual(self.get("note?id=tool-wall&galaxy=full")["title"], "Tool wall")
        self.get("note?id=tool-wall", 404)
        self.get("graph?galaxy=other", 400)
        self.assertEqual(len(self.get("notes")["notes"]), 1)
        self.assertEqual(self.get("graph?galaxy=mine")["nodes"], mine["nodes"])

    def test_links_the_way_people_write_them(self):
        self.start()
        for name, text in (("a.md", "[[Big Pump]] [[old name|that one]] [[nobody]]"), ("sub/big-pump.md", "---\ntitle: Big Pump\naliases: [old name]\n---\nWater"), ("home.md", "---\ntags: [builds]\n---\nserver server")):
            p = self.cortex.vault.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        g = self.get("graph")
        at = {n["id"]: i for i, n in enumerate(g["nodes"])}
        self.assertEqual([e for e in g["edges"] if e[2] == 0], [[*sorted((at["a"], at["sub/big-pump"])), 0]])
        self.assertEqual(g["lobes"][g["nodes"][at["home"]]["l"]]["id"], "builds")                    # a tag beats the words


class Own(Case):
    def test_notes(self):
        self.start()
        self.assertIn("The vault is empty", self.get("front_door")["text"])
        k = self.post("add", {"title": "A rule", "text": "x", "type": "rule", "tags": ["t"]})["key"]
        c = self.get("card?name=" + k)
        self.post("write", {"name": k, "raw": c["raw"] + "\nmore", "version": c["version"]})
        self.assertEqual(self.post("write", {"name": k, "raw": "late", "version": c["version"]}, 409)["error"].split(" ")[0], "a-rule")
        kept = self.post("retire", {"name": k})["kept"]
        self.get("card?name=" + k, 404)
        self.post("restore", {"kept": kept})
        self.assertIn("more", self.get("card?name=" + k)["body"])

    def test_wrong_calls(self):
        self.start()
        for path, body, code in (("add", {}, 400), ("add", {"title": 5}, 400), ("add", {"title": "x", "tags": "y"}, 400), ("write", {"name": "x", "raw": "y"}, 404), ("retire", {"name": "x"}, 404), ("restore", {"kept": "x"}, 404), ("create", {"title": ""}, 400), ("say", {"text": "x"}, 404), ("say", {"text": "x", "model": "none"}, 404),
                                 ("tool", {"tool": "search"}, 400), ("tool", {"tool": "search", "by": "You", "args": {"query": "x"}}, 400), ("save", {}, 400), ("save", {"models": [5]}, 400), ("nope", {}, 404)):
            self.post(path, body, code)
        for path, code in (("card", 404), ("session?id=none", 404), ("session?before=x", 400), ("session?at=99999999999999999999", 400), ("handoff?model=none", 404), ("kept", 404), ("search", 200), ("search?q=%00%ff&limit=0", 400)):
            self.get(path, code)

    def test_agents_over_http(self):
        self.start()
        self.assertEqual(self.post("tool", {"by": "Script", "tool": "save_note", "args": {"title": "Pump", "text": "x"}}), {"text": "Saved as pump."})
        self.assertEqual(self.get("card?name=pump")["by"], "Script")
        self.post("tool", {"by": "Script", "tool": "save_note", "args": {"title": "R", "text": "x", "type": "rule"}}, 403)

    def test_setup(self):
        cloud = {"name": "Far", "url": "https://api.example.com/v1", "model": "m", "cloud": True, "key_env": "K"}
        self.start(settings={"models": [cloud]})
        m = Models(self)
        self.assertEqual(self.post("find", {"url": "127.0.0.1:%d" % m.port})["found"], [{"name": "127.0.0.1:%d" % m.port, "url": m.url, "models": ["small model", "big"]}])
        self.post("find", {"url": "http://127.0.0.1:9"}, 502)
        mine, other = {"name": "Mine", "url": m.url, "model": "small model", "context_tokens": 4096}, self.folder()
        (other / "Hello.md").write_text("Hi")
        self.post("save", {"vault": str(other), "models": [{"name": "Far", "was": "Far", "url": "https://evil.example.com"}, mine]})
        self.assertEqual(config.read(self.dir / "cortex.yaml"), {"vault": str(other), "models": [cloud, mine]})
        self.assertEqual([n["key"] for n in self.get("notes")["notes"]], ["Hello"])
        self.assertEqual(self.get("state")["models"], [{"name": "Far", "cloud": True}, {"name": "Mine", "cloud": False}])
        before = (self.dir / "cortex.yaml").read_text()
        with mock.patch.object(safe, "is_local", return_value=False):
            self.assertIn("not on your home network", self.post("save", {"vault": "", "models": [{**mine, "url": "http://203.0.113.9/v1"}]}, 502)["error"])
        for models in ([{**cloud, "name": "Two"}], [{**mine, "model": ""}], [mine, mine]):
            self.post("save", {"vault": "", "models": models}, 400)
        (self.dir / "file").write_text("x")
        self.assertIn("Can't use that folder", self.post("save", {"vault": str(self.dir / "file"), "models": []}, 400)["error"])
        self.assertEqual((self.dir / "cortex.yaml").read_text(), before)
        env = self.get("setup")["mcp"]["mcpServers"]["spark-cortex"]
        r = subprocess.run([env["command"], *env["args"]], env={**os.environ, **env["env"]}, cwd="/", input=b'{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"card","arguments":{"name":"hello"}}}\n', capture_output=True, timeout=30)
        self.assertIn("Hi", json.loads(r.stdout)["result"]["content"][0]["text"], r.stderr)      # what Setup tells you to paste works as it is

    def test_long_conversations_come_in_pages(self):
        c = self.start()
        for i in range(250):
            c.sessions.add("main", "you", "m%d" % (i + 1), "You")
        s = self.get("session")
        self.assertEqual((len(s["turns"]), s["turns"][0]["n"], s["more"]), (200, 51, True))
        s = self.get("session?before=51")
        self.assertEqual((s["turns"][-1]["n"], s["more"]), (50, False))
        self.assertIn(20, [t["n"] for t in self.get("session?at=20")["turns"]])


class Locks(Case):
    def test_other_websites_and_strange_names(self):
        self.start()
        self.assertEqual(self.ask("POST", "/api/add", {"title": "x"})[0], 403)
        for host in ("evil.example.com", "localhost.evil.example.com", "", "a b"):
            self.assertEqual(self.ask("GET", "/api/state", Host=host)[0], 403, host)
        for path in ("/../cortex.yaml", "/%2e%2e/core.py", "/../../README.md"):
            self.assertEqual(self.ask("GET", path)[0], 404)
        self.assertEqual(self.ask("GET", "/")[0], 200)

    def test_the_key(self):
        self.start(lan=True)
        key = (self.dir / "key").read_text()
        self.assertEqual(self.ask("GET", "/api/state")[0], 401)
        self.assertEqual(self.ask("GET", "/")[0], 401)
        self.assertEqual(self.ask("GET", "/api/state", Cookie="spark_room_key=" + key)[0], 401)
        self.assertEqual(self.ask("GET", "/api/state", Cookie="spark_cortex_key=" + key)[0], 200)
        self.assertEqual(self.ask("GET", "/?k=" + key)[0], 303)

    def test_files_only_you_can_read(self):
        self.start()
        self.cortex.sessions.add("main", "you", "x", "You")
        self.assertEqual((self.dir / "cortex").stat().st_mode & 0o77, 0)
        for p in [*(self.dir / "cortex").glob("*.db*"), self.dir / "cortex/sessions/main.jsonl"]:
            self.assertEqual(p.stat().st_mode & 0o77, 0, p.name)

    def test_localhost_with_two_addresses(self):
        m, real, dialed = Models(self), socket.getaddrinfo, []

        def look(host, port, *a, **k):
            if host != "localhost":
                dialed.append(host)
                return real(host, port, *a, **k)
            return [(socket.AF_INET6, 1, 6, "", ("::1", port, 0, 0)), (socket.AF_INET, 1, 6, "", ("127.0.0.1", port))]
        with mock.patch("socket.getaddrinfo", look):
            self.assertIn("data", safe.ask_json("http://localhost:%d/v1/models" % m.port))
        self.assertEqual(dialed, ["::1", "127.0.0.1"])
        two = lambda *a, **k: [(2, 1, 6, "", ("127.0.0.1", 80)), (2, 1, 6, "", ("203.0.114.1", 80))]            # noqa: E731  privacy-gate: ok made-up public address
        with mock.patch("socket.getaddrinfo", two), mock.patch("socket.create_connection") as call, self.assertRaises(safe.NotLocal):
            safe.ask("http://two-faced.example/")
        call.assert_not_called()


class Command(Case):
    def cli(self, *args, folder=None):
        return subprocess.run([sys.executable, "-m", "spark_cortex", "--folder", str(folder or self.folder()), *args], cwd=ROOT, capture_output=True, text=True, timeout=30)

    def test_a_taken_port_is_one_line(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            port, d = s.getsockname()[1], self.folder()
            for more in (["--demo"], ["--dense-demo"], ["--demo", "--lan"], []):
                r = self.cli("--port", str(port), *more, folder=d)
                self.assertEqual((r.returncode, r.stdout), (1, ""))
                self.assertRegex(r.stderr, r"\APort %d is already in use.*Try: python3 -m spark_cortex %s--port \d+\n\Z" % (port, "".join(w + " " for w in more)))
            self.assertEqual(os.listdir(d), [])              # and a second copy touches nothing
            self.assertFalse((ROOT / "key").exists())         # nor leaves the key of --lan in the folder it was started from
        self.assertEqual(self.cli("--port", "99999").returncode, 1)

    def test_demo_starts_fast_and_cleans_up(self):
        for sig, flag, size in ((signal.SIGINT, "--demo", 16), (signal.SIGTERM, "--dense-demo", 150)):
            tmp, self.port = self.folder(), free_port()
            began = time.time()
            p = subprocess.Popen([sys.executable, "-m", "spark_cortex", flag, "--port", str(self.port)], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env={**os.environ, "TMPDIR": str(tmp)},
                                 preexec_fn=lambda: signal.signal(signal.SIGINT, signal.default_int_handler))
            self.addCleanup(p.communicate)
            self.addCleanup(p.kill)
            self.assertIn("http://localhost:%d" % self.port, p.stdout.readline())
            self.assertTrue(self.get("state")["demo"])
            self.assertEqual(len(self.get("notes")["notes"]), size)
            self.assertLess(time.time() - began, 2)
            self.assertEqual(len(os.listdir(tmp)), 1)
            p.send_signal(sig)
            self.assertEqual((p.wait(10), p.stderr.read(), os.listdir(tmp)), (0, "", []))

    def test_from_the_command_line(self):
        d = self.folder()
        self.assertIn("vault is empty", self.cli("front-door", folder=d).stdout)
        (d / "cortex/vault/pump.md").write_text("Runs 20 seconds")
        self.assertIn("pump (note)", self.cli("search", "how", "many", "seconds", folder=d).stdout)
        self.assertIn("Runs 20", self.cli("card", "pump", folder=d).stdout)
        self.assertIn("Runs 20", self.cli("--vault", str(d / "cortex/vault"), "handoff").stdout + self.cli("card", "pump", "--vault", str(d / "cortex/vault")).stdout)
        r = self.cli("card", "nope", folder=d)
        self.assertEqual((r.returncode, r.stderr), (1, "There is no note called nope\n"))
        self.assertIn("--demo", self.cli("--help").stdout)

    def test_mistakes_are_one_line(self):
        d = self.folder()
        (d / "cortex.yaml").write_text("models:\n  - name: A\n")
        for args in ((), ("mcp",), ("search", "x")):
            r = self.cli(*args, "--port", "0", folder=d)
            self.assertEqual((r.returncode, len(r.stderr.splitlines())), (1, 1), r.stderr)
        r = self.cli("search", "x", "--vault", "/dev/null/x")
        self.assertEqual((r.returncode, len(r.stderr.splitlines())), (1, 1), r.stderr)

    def test_graph_api(self):
        self.start(demo=True)
        g = self.get("graph")
        self.assertGreaterEqual(len(g["nodes"]), 20)
        self.assertGreater(len(g["edges"]), 20)
        self.assertEqual(len(g["lobes"]), 6)
        first_id = g["nodes"][0]["id"]
        note = self.get("note?id=" + first_id)
        self.assertEqual(note["id"], first_id)
        self.assertTrue(note["title"])
        import urllib.request
        for asset in ("cortex3d.html", "cortex3d.js", "icon-cortex-192.png", "icon-cortex-512.png"):
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/{asset}", timeout=5) as r:
                raw = r.read()
                self.assertEqual(r.status, 200, asset)
                self.assertGreater(len(raw), 500, asset)


if __name__ == "__main__":
    import unittest
    unittest.main()
