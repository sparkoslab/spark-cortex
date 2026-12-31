"""The MCP server: any agent that speaks the Model Context Protocol gets the tools in tools.py. It talks over standard input and output,
one line of JSON per message, so it opens no port. The agent starts it by itself with: python3 -m spark_cortex mcp"""
import json
import sys

from . import Problem, __version__, config, tools

VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
HOW = """This is the person's own memory, shared by every AI model they use. Call front_door at the start of a conversation and follow the rules there.
Search before you say you don't know. Save decisions and facts that will matter later. Log the conversation with log, so the next model can carry on."""


class Server:
    def __init__(self, cortex, name=None):
        self.cortex, self.fixed, self.by = cortex, name, name or "agent"

    def handle(self, m):
        """The answer to one message, or None when it doesn't want one."""
        if not isinstance(m, dict) or m.get("jsonrpc") != "2.0" or not isinstance(m.get("method"), str):
            if isinstance(m, dict) and ("result" in m or "error" in m):
                return None
            return self.error(m.get("id") if isinstance(m, dict) else None, -32600, "not a JSON-RPC 2.0 request")
        if "id" not in m:
            return None
        method, p = m["method"], m.get("params") if isinstance(m.get("params"), dict) else {}
        if method == "initialize":
            who = p.get("clientInfo") if isinstance(p.get("clientInfo"), dict) else {}
            name = " ".join(str(who.get("title") or who.get("name") or "agent").split())
            if not self.fixed:
                self.by = "agent (%s)" % name if name.lower() in config.RESERVED else name          # nobody signs as the person
            asked = p.get("protocolVersion")
            return self.result(m, {"protocolVersion": asked if asked in VERSIONS else VERSIONS[0], "capabilities": {"tools": {}}, "serverInfo": {"name": "spark-cortex", "title": "Spark Cortex", "version": __version__}, "instructions": HOW})
        if method == "ping":
            return self.result(m, {})
        if method == "tools/list":
            return self.result(m, {"tools": tools.listing()})
        if method == "tools/call":
            if p.get("name") not in tools.TOOLS:
                return self.error(m["id"], -32602, "There is no tool called %s" % p.get("name"))
            try:
                text, bad = tools.call(self.cortex, self.by, p["name"], p.get("arguments")), False
            except Problem as e:
                text, bad = str(e), True
            except Exception as e:
                print("Error in %s: %r" % (p["name"], e), file=sys.stderr, flush=True)
                text, bad = "Something went wrong in Spark Cortex: %s: %s" % (type(e).__name__, e), True
            return self.result(m, {"content": [{"type": "text", "text": text}], "isError": bad})
        return self.error(m["id"], -32601, "unknown method " + method)

    @staticmethod
    def result(m, r):
        return {"jsonrpc": "2.0", "id": m["id"], "result": r}

    @staticmethod
    def error(id, code, text):
        return {"jsonrpc": "2.0", "id": id, "error": {"code": code, "message": text}}

    def run(self, read, write):
        for line in iter(read.readline, b""):
            if not line.strip():
                continue
            try:
                m = json.loads(line)
            except ValueError:
                out = self.error(None, -32700, "not JSON")
            else:
                out = [a for a in map(self.handle, m) if a] or None if isinstance(m, list) and m else self.handle(m)
            if out is not None:
                write.write(json.dumps(out).encode() + b"\n")
                write.flush()
