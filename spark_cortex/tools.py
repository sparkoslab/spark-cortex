"""What an agent can do, in one table. The MCP server, the HTTP door and the chat on the page all use this same table.

Agents read everything and write notes under their own name. They can't make, change or retire a note of the type "rule": every model
reads the rules first, so only the person writes those (on the page or in an editor)."""
from . import Problem, notes
from .sessions import MAIN

TEXT, NUMBER, WORDS = {"type": "string"}, {"type": "integer", "minimum": 1}, {"type": "array", "items": {"type": "string"}}


def _t(schema, about):
    return {**schema, "description": about}


def _body(text):
    """Only the text. Properties at the top would let an agent slip in a rule."""
    while True:
        lines, body = notes.split(text.lstrip("\ufeff \r\n"))
        if lines is None:
            return body
        text = body


def _not_a_rule(c, name):
    card = c.vault.card(name)
    if card["type"] == "rule":
        raise Problem('"%s" is a rule, and only the person changes rules. Say what you would change, or save it as an idea' % card["title"], 403)
    return card


def search(c, by, a):
    hits = c.vault.search(a["query"], a.get("limit") or 8)
    return "\n".join("- %s (%s): %s%s\n  %s" % (h["key"], h["type"], h["description"] or h["title"], " [replaced by %s]" % h["replaced_by"] if h["replaced_by"] else "", h["bit"].replace("\2", "").replace("\3", "")) for h in hits) or "Nothing in the notes matches. Try other words, or recall for old conversations."


def card(c, by, a):
    if notes.link_name(a["name"]) in ("MEMORY", "FRONT_DOOR"):
        return c.vault.page(notes.link_name(a["name"]))
    n = c.vault.card(a["name"])
    out = ["name: " + n["key"], "type: " + n["type"], "version: " + n["version"], "last changed: %s%s" % (n["updated"], " by " + n["by"] if n["by"] else "")]
    if n["replaced_by"]:
        out.append("REPLACED BY: %s. Read that one instead" % n["replaced_by"])
    if n["linked_from"]:
        out.append("linked from: " + ", ".join(n["linked_from"]))
    return "\n".join(out) + "\n\n" + n["body"].strip()


def recall(c, by, a):
    hits = c.sessions.recall(a["query"], a.get("limit") or 8, a.get("session"))
    out = []
    for h in hits:
        near = c.sessions.around(h["session"], h["n"], 1)
        out.append("## %s, message %d, %s\n" % (h["session"], h["n"], h["at"]) + "\n".join("%s%s: %s" % ("> " if t["n"] == h["n"] else "", t["by"], t["text"]) for t in near))
    return "\n\n".join(out) or "Nothing in the old conversations matches."


def save_note(c, by, a):
    kind = (a.get("type") or "note").strip().lower()
    if kind == "rule":
        raise Problem("Only the person makes rules. Save it with the type idea and tell them about it", 403)
    if a.get("replaces"):
        _not_a_rule(c, a["replaces"])
    key = c.vault.add(a["title"], _body(a["text"]), by, kind, a.get("tags") or (), a.get("description") or "", a.get("replaces"))
    return "Saved as %s." % key


def change_note(c, by, a):
    n = _not_a_rule(c, a["name"])
    if a.get("text") is None and a.get("description") is None and a.get("tags") is None:
        raise Problem("Nothing to change: send a text, a description or tags")
    key = c.vault.edit(n["key"], by, a["version"], None if a.get("text") is None else _body(a["text"]), description=a.get("description"), tags=a.get("tags"))
    return "Changed %s. Its version is now %s. The one before is in the archive." % (key, c.vault.card(key)["version"])


def retire_note(c, by, a):
    return "%s is in the archive now as %s. It can be brought back." % (a["name"], c.vault.retire(_not_a_rule(c, a["name"])["key"], by, a.get("why") or ""))


def log(c, by, a):
    who = a.get("who") or "agent"
    if who not in ("you", "agent"):
        raise Problem('who is "you" for the person or "agent" for yourself')
    n = c.sessions.add(a.get("session") or MAIN, who, a["text"], by if who == "agent" else "You", **({"via": by} if who == "you" else {}))
    return "Saved as message %d." % n


def handoff(c, by, a):
    return c.pack(a.get("session") or MAIN, a.get("tokens"))["text"]


def sessions(c, by, a):
    return "\n".join("- %s: %s, %d messages, last %s" % (s["id"], s["title"], s["turns"], s["last"] or "never") for s in c.sessions.list())


TOOLS = {t[0]: t for t in [
    ("front_door", "Read this first in every conversation: the person's rules, what is going on right now, and what changed lately.", {}, [], lambda c, by, a: c.vault.front_door()),
    ("search", "Search the shared notes. Finds words, their endings, parts of words and small typos. It doesn't know synonyms, so try other words too.", {"query": TEXT, "limit": NUMBER}, ["query"], search),
    ("card", "Open one note: its text, its version and which notes link to it.", {"name": _t(TEXT, "the name from search or from [[double brackets]]")}, ["name"], card),
    ("recall", "Search everything that was ever said in the saved conversations, with any model.", {"query": TEXT, "limit": NUMBER, "session": _t(TEXT, "only this session")}, ["query"], recall),
    ("save_note", "Save something worth keeping as a new note: one fact or decision per note. Search first, and change the existing note if there is one.",
     {"title": TEXT, "text": _t(TEXT, "Markdown. Link other notes with [[name]]"), "description": _t(TEXT, "one line for the index"), "type": _t(TEXT, "now, project, howto, reference, person, note or idea"), "tags": WORDS,
      "replaces": _t(TEXT, "the note this one takes the place of")}, ["title", "text"], save_note),
    ("change_note", "Change a note. Open it with card first and send its version along. The version before is kept.", {"name": TEXT, "version": TEXT, "text": _t(TEXT, "the whole new text"), "description": TEXT, "tags": WORDS}, ["name", "version"], change_note),
    ("retire_note", "Move a note that is no longer true to the archive. Nothing is deleted.", {"name": TEXT, "why": TEXT}, ["name", "why"], retire_note),
    ("log", "Add a message to the shared conversation, so other models can read it later. Log what the person asked (who: you) and what you answered (who: agent).",
     {"text": TEXT, "who": {"type": "string", "enum": ["you", "agent"]}, "session": _t(TEXT, "main if left out")}, ["text"], log),
    ("sessions", "List the saved conversations.", {}, [], sessions),
    ("handoff", "Everything needed to carry on a conversation another model started: rules, matching notes and the latest messages.", {"session": _t(TEXT, "main if left out"), "tokens": _t(NUMBER, "about how long it may be")}, [], handoff)]}


def listing(names=None):
    return [{"name": n, "description": about, "inputSchema": {"type": "object", "properties": props, "required": need}} for n, about, props, need, _ in TOOLS.values() if names is None or n in names]


def call(cortex, by, name, args):
    if name not in TOOLS:
        raise Problem("There is no tool called %s. There are: %s" % (name, ", ".join(TOOLS)), 404)
    _, _, props, need, fn = TOOLS[name]
    args = {k: v for k, v in (args or {}).items() if v is not None} if isinstance(args, dict) or not args else None
    if args is None:
        raise Problem("The arguments should be a JSON object")
    for k in need:
        if k not in args:
            raise Problem("%s needs %s" % (name, " and ".join(need)))
    for k, v in list(args.items()):
        kind = props.get(k, {}).get("type")
        if kind == "integer" and isinstance(v, str) and v.strip().isdigit():          # small models often quote their numbers
            args[k] = v = int(v)
        if kind == "array" and isinstance(v, str):
            args[k] = v = [x.strip() for x in v.strip("[]").split(",") if x.strip(" \"'")]
        good = {"string": isinstance(v, str), "integer": isinstance(v, int) and not isinstance(v, bool), "array": isinstance(v, list) and all(isinstance(x, str) for x in v), None: False}[kind]
        if not good:
            raise Problem("%s doesn't take %s" % (name, k) if kind is None else "%s should be %s" % (k, {"string": "text", "integer": "a whole number", "array": "a list of texts"}[kind]))
    return fn(cortex, by, args)
