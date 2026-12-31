"""One note: a Markdown file with an optional block of properties on top, the way Obsidian writes them.

    ---
    description: Bed leveling, the way that works
    type: howto
    tags: [printer, first-layer]
    ---
    # Leveling the bed
    Text with [[links]] to other notes.

Reading is forgiving: a line we don't understand is ignored. Changing is careful: only the properties we set are touched, and every other
line stays exactly as you wrote it."""
import json
import re
import unicodedata

KEY = re.compile(r"([^\s:#\-\[{\"'][^:]*?)\s*:(?:\s+(.*?))?\s*$")
LINK = re.compile(r"\[\[([^\[\]|#\n]+)(?:#[^\[\]|\n]*)?(?:\\?\|[^\[\]\n]*)?\]\]")
TAG = re.compile(r"(?<![\w#/&])#([^\W\d][\w/-]*)")
CODE = re.compile(r"^(```|~~~).*?^\1[^\n]*$|`[^`\n]+`", re.S | re.M)
WINDOWS = {"con", "prn", "aux", "nul", *("com%d" % i for i in range(1, 10)), *("lpt%d" % i for i in range(1, 10))}


def split(text):
    """(property lines or None, the rest)"""
    lines = re.findall(r"[^\n]*\n|[^\n]+", text)
    if lines and lines[0].lstrip("\ufeff").rstrip() == "---":
        for i, line in enumerate(lines[1:], 1):
            if line.rstrip() in ("---", "..."):
                return lines[1:i], "".join(lines[i + 1:])
    return None, text


def _plain(s):
    s = s.strip()
    if len(s) > 1 and s[0] == s[-1] == "'":
        return s[1:-1].replace("''", "'")
    if s[:1] == '"':
        try:
            return json.loads(s)
        except ValueError:
            return s.strip('"')
    return re.split(r"\s#\s", s)[0].strip()


def _value(s):
    s = s.strip()
    if s[:1] == "[" and s[-1:] == "]" and s[:2] != "[[":
        return [_plain(x) for x in re.findall(r"""\s*("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|\[\[[^\]]*\]\]|[^,]+)\s*(?:,|$)""", s[1:-1]) if x.strip()]
    return _plain(s)


def _entries(lines):
    """[(name, first line, line after the last)]: a property owns the indented and dashed lines below it."""
    out = []
    for i, line in enumerate(lines):
        m = KEY.match(line.rstrip("\r\n"))
        if m:
            out.append([m.group(1), i, i + 1])
        elif out and (line[:1] in " \t-" or not line.strip()):
            out[-1][2] = i + 1
    return out


def properties(lines):
    out = {}
    for name, a, b in _entries(lines or []):
        first, below = (KEY.match(lines[a].rstrip("\r\n")).group(2) or "").strip(), [x.strip() for x in lines[a + 1:b] if x.strip()]
        if first in ("", "|", ">", "|-", ">-") and below:
            dashed = [x[1:] for x in below if x.startswith("-")]
            out[name] = [_plain(x) for x in dashed if x.strip()] if not first and dashed else ("\n" if first[:1] == "|" else " ").join(below)
        else:
            out[name] = _value(first)
    return out


def _write(v):
    if isinstance(v, (list, tuple)):
        return "[%s]" % ", ".join(_write(x) for x in v)
    v = str(v)
    if re.fullmatch(r"[^\W_][\w ./()'+-]*", v) and not re.fullmatch(r"(?i)true|false|null|yes|no|on|off|y|n|[\d.]+(e[+-]?\d+)?|0[xob]\w+", v) and v == v.strip() or re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", v):
        return v
    return json.dumps(v, ensure_ascii=False)


def change(text, values):
    """The same text with these properties set. None takes one out."""
    lines, body = split(text)
    lines, end = list(lines or []), "\r\n" if "\r\n" in text else "\n"
    for name, v in values.items():
        at = next(((a, b) for n, a, b in _entries(lines) if n == name), None)
        new = [] if v is None or v == [] else ["%s: %s%s" % (name, _write(v), end)]
        if at:
            lines[at[0]:at[1]] = new
        else:
            lines += new
    return "---%s%s---%s%s" % (end, "".join(lines), end, body) if lines else body


def _list(v):
    return [x.strip() for x in (v if isinstance(v, list) else re.split(r"[,\s]+", v or "")) if x and x.strip()]


def link_name(s):
    """"[[Name|shown]]" or "Name.md" as a plain name."""
    s = (s or "").strip()
    m = LINK.fullmatch(s)
    s = (m.group(1) if m else s).strip().strip("/")
    return s[:-3] if s.lower().endswith(".md") else s


def read(text, stem):
    """Everything the vault wants to know about one note."""
    lines, body = split(text)
    p = properties(lines)
    said = CODE.sub(" ", body)
    head = re.search(r"^#\s+(.+?)\s*#*\s*$", said, re.M)
    first = next((x.strip() for x in said.splitlines() if x.strip() and not re.match(r"\s*(#+\s|```|---|\||!\[)", x)), "")
    first = re.sub(r"^(?:[-*+>]|\d+[.)])\s+(?:\[.\]\s+)?", "", first)
    text_of = lambda k: p[k].strip() if isinstance(p.get(k), str) else ""            # noqa: E731
    links = [link_name(m.group(0)) for m in LINK.finditer(said)]
    replaces = p.get("replaces") or []
    return {"title": text_of("title") or (head.group(1) if head else "") or re.sub(r"[-_]+", " ", stem).strip().capitalize() or stem,
            "description": text_of("description") or (first if len(first) <= 200 else first[:200].rsplit(" ", 1)[0] + " ..."),
            "type": text_of("type").lower() or "note", "by": text_of("by"), "updated": text_of("updated") or text_of("created"),
            "tags": list(dict.fromkeys([t.lstrip("#") for t in _list(p.get("tags") or p.get("tag"))] + TAG.findall(said))),
            "aliases": p["aliases"] if isinstance(p.get("aliases"), list) else [text_of("aliases")] if text_of("aliases") else [],
            "replaces": [link_name(x) for x in (replaces if isinstance(replaces, list) else [replaces])], "links": list(dict.fromkeys(links)), "body": body}


def slug(title):
    """A file name every system accepts. Letters of any alphabet stay."""
    s = re.sub(r"[\W_]+", "-", unicodedata.normalize("NFKC", title).lower()).strip("-")
    while len(s.encode()) > 120:                            # file systems stop at 255 bytes, and the archive adds a date
        s = s[:-1]
    s = s.strip("-") or "note"
    return s + "-note" if s in WINDOWS else s
