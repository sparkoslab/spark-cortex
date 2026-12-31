"""Talking to a model: any server that speaks the OpenAI chat format (Ollama, LM Studio, llama.cpp, vLLM, and most cloud services)."""
import json
import os
import re

from . import Problem, safe, tools

ROUNDS = 12      # times a model may use a tool before it has to answer. One that is still searching after that goes in circles
HANDY = ("search", "card", "recall", "save_note", "change_note", "retire_note")
PLACES = [("Ollama", 11434), ("LM Studio", 1234), ("llama.cpp", 8080), ("vLLM", 8000)]


def answer(conf, messages, use):
    """The model's answer as text. use(name, args) runs a tool and returns text."""
    head = {}
    if conf.get("key_env"):
        key = os.environ.get(conf["key_env"])
        if not key:
            raise safe.NoAnswer("its key is missing: the environment variable %s is empty" % conf["key_env"])
        head["Authorization"] = "Bearer " + key
    messages = list(messages)
    offered = [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["inputSchema"]}} for t in tools.listing(HANDY)]
    for i in range(ROUNDS + 1):
        if i == ROUNDS:
            offered = []
        body = {"model": conf["model"], "stream": False, "messages": messages, **({"tools": offered} if offered else {})}
        try:
            out = safe.ask_json(conf["url"] + "/chat/completions", method="POST", headers=head, body=body, timeout=conf["wait"], allow_internet=conf["cloud"])
        except safe.NoAnswer as e:
            if offered and i == 0 and e.status in (400, 422, 500, 501) and "tool" in e.said.lower():     # a model that can't use tools still gets the rules, the notes and the conversation
                offered = []
                try:
                    out = safe.ask_json(conf["url"] + "/chat/completions", method="POST", headers=head, body={k: v for k, v in body.items() if k != "tools"}, timeout=conf["wait"], allow_internet=conf["cloud"])
                except safe.NoAnswer as again:
                    raise _worded(again) from None
            else:
                raise _worded(e) from None
        try:
            said = out["choices"][0]["message"]
            text, calls = said.get("content"), said.get("tool_calls")
        except (KeyError, IndexError, TypeError, AttributeError):
            text, calls = None, None
        calls = [c for c in calls if isinstance(c, dict) and isinstance(c.get("function"), dict)] if isinstance(calls, list) and offered else []
        if not calls:
            text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).split("</think>")[-1].strip() if isinstance(text, str) else ""
            if not text:
                raise safe.NoAnswer("the model sent an empty answer")
            return text
        calls = [{"id": str(c.get("id") or "call_%d_%d" % (i, n)), "type": "function", "function": {"name": str(c["function"].get("name")), "arguments": c["function"].get("arguments") if isinstance(c["function"].get("arguments"), str) else json.dumps(c["function"].get("arguments") or {})}} for n, c in enumerate(calls)]
        messages.append({"role": "assistant", "content": text if isinstance(text, str) else "", "tool_calls": calls})
        for c in calls:
            try:
                args = json.loads(c["function"]["arguments"] or "{}")
                if c["function"]["name"] not in HANDY:
                    raise Problem("There is no tool called %s" % c["function"]["name"])
                got = use(c["function"]["name"], args)
            except ValueError:
                got = "Error: the arguments are not JSON"
            except Problem as e:
                got = "Error: %s" % e
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": got})


def _worded(e):
    """The server's own words help: "model not found", "context too long"."""
    try:
        m = json.loads(e.said).get("error")
        m = m.get("message") if isinstance(m, dict) else m
    except (ValueError, AttributeError):
        m = None
    return safe.NoAnswer("%s: %s" % (e, m.strip()[:300]) if isinstance(m, str) and m.strip() else str(e))


def at(url, timeout=2):
    """The models a server offers, or NoAnswer."""
    data = safe.ask_json(url.rstrip("/") + "/models", timeout=timeout).get("data")
    return [m["id"] for m in data if isinstance(m, dict) and isinstance(m.get("id"), str)] if isinstance(data, list) else []


def find(url=""):
    """[{name, url, models}] on this computer, or at one address."""
    if url:
        url = url if re.match(r"https?://", url) else "http://" + url
        u, _ = safe.split(url)
        for one in dict.fromkeys((url.rstrip("/"), "%s://%s/v1" % (u.scheme, u.netloc))):
            try:
                got = at(one, 6)
            except safe.NotLocal:
                raise
            except safe.NoAnswer:
                continue
            if got:
                return [{"name": u.netloc.rpartition("@")[2], "url": one, "models": got}]
        raise Problem("Nothing found at %s. Is the model server running there, and may other computers reach it?" % u.netloc.rpartition("@")[2], 502)
    out = []
    for name, port in PLACES:
        try:
            got = at("http://localhost:%d/v1" % port, 1)
        except safe.NoAnswer:
            continue
        if got:
            out.append({"name": name, "url": "http://localhost:%d/v1" % port, "models": got})
    return out
