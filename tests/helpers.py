"""Pretend things the tests talk to: a model server, and a running Spark Cortex on a free port."""
import argparse
import http.client
import json
import os
import socket
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from spark_cortex import config, web
from spark_cortex.__main__ import Page
from spark_cortex.core import Cortex
from spark_cortex.vault import Vault

ROOT = Path(__file__).resolve().parents[1]


class Models:
    """An OpenAI-style server. reply(body) is the text the model writes, a message as a dict, or (status, raw text)."""

    def __init__(self, test, reply=None):
        self.asked, self.heads, self.reply = [], [], reply or (lambda body: "Hello.")
        me = self

        class H(BaseHTTPRequestHandler):
            def out(self, code, raw):
                self.send_response(code)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                self.out(*((200, json.dumps({"data": [{"id": "small model"}, {"id": "big"}]}).encode()) if self.path == "/v1/models" else (404, b"")))

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                me.asked.append(body)
                me.heads.append(dict(self.headers))
                got = me.reply(body)
                if isinstance(got, tuple):
                    return self.out(got[0], got[1].encode())
                self.out(200, json.dumps({"choices": [{"message": got if isinstance(got, dict) else {"content": got}}]}).encode())

            def log_message(self, *a):
                pass
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = srv.server_address[1]
        self.url = "http://127.0.0.1:%d/v1" % self.port
        threading.Thread(target=srv.serve_forever, args=(.05,), daemon=True).start()
        test.addCleanup(srv.server_close)
        test.addCleanup(srv.shutdown)


def calls(*pairs):
    """A model message that uses tools."""
    return {"content": None, "tool_calls": [{"id": "c%d" % i, "type": "function", "function": {"name": n, "arguments": a if isinstance(a, str) else json.dumps(a)}} for i, (n, a) in enumerate(pairs)]}


def wait(fn, what="", secs=15):
    end = time.time() + secs
    while True:
        got = fn()
        if got:
            return got
        if time.time() > end:
            raise AssertionError("waited too long: " + what)
        time.sleep(.02)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Case(unittest.TestCase):
    def folder(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Path(tmp.name).resolve()

    def vault(self, folder=None, data=None):
        self.dir = folder or self.folder() / "vault"
        self.data = data or self.folder()
        v = Vault(self.dir, self.data)
        self.addCleanup(v.close)
        return v

    def editor(self, name, text, later=0):
        """Another program saves a file in the vault."""
        p = self.dir / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(text if isinstance(text, bytes) else text.encode())
        t = time.time_ns() + int(later * 1e9)
        os.utime(p, ns=(t, t))
        return p

    def start(self, demo=False, settings=None, lan=False, folder=None):
        self.dir = folder or self.folder()
        if settings is not None:
            config.save(self.dir / "cortex.yaml", settings)
        self.cortex = Cortex(self.dir, demo)
        if demo:
            self.cortex.actor.pace = .05
        self.site = Page(self.cortex).build()
        srv = web.start(self.site, argparse.Namespace(port=0, lan=lan, demo=False, dense_demo=False, host_name=[]), self.dir)
        self.port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, args=(.05,), daemon=True).start()
        self.addCleanup(self.cortex.close)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return self.cortex

    def ask(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            c.request(method, path, json.dumps(body) if body is not None else None, {k.replace("_", "-"): v for k, v in headers.items()})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def get(self, path, code=200):
        got, out = self.ask("GET", "/api/" + path)
        self.assertEqual(got, code, out)
        return json.loads(out)

    def post(self, path, body, code=200):
        got, out = self.ask("POST", "/api/" + path, body, X_Spark="1")
        self.assertEqual(got, code, out)
        return json.loads(out)

    def answered(self, session="main"):
        """Waits for the model, then gives the last message."""
        wait(lambda: session not in self.get("state")["busy"], "the answer")
        return self.get("session?id=" + session)["turns"][-1]
