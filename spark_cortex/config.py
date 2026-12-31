"""cortex.yaml: reading, checking and writing it. No package needed.

This reads the plain part of YAML that a settings file uses: names, values, lists and comments, indented with spaces. Anything fancier
gets an error with the line number instead of a guess. What it writes is ordinary YAML that any other YAML reader understands."""
import json
import os
import re
import shutil
from pathlib import Path

TOP = """# Spark Cortex settings. The app writes this file when you use Setup, and you can edit it by hand while the app is stopped.
# Comments you add yourself are lost the next time the app saves. The version before that is always in cortex.yaml.bak.
"""


class ConfigError(Exception):
    pass


# ---- reading ----
def uncomment(s):
    quote, i = "", 0
    while i < len(s):
        c = s[i]
        if quote:
            if c == "\\" and quote == '"':
                i += 1
            elif c == quote:
                quote = ""
        elif c in "\"'" and (i == 0 or s[i - 1] in " :-[{,"):
            quote = c
        elif c == "#" and (i == 0 or s[i - 1] == " "):
            return s[:i]
        i += 1
    return s


def scalar(s, n):
    if s[0] in '"[{':
        try:
            return json.loads(s)
        except ValueError:
            raise ConfigError("line %d: can't read %s" % (n, s)) from None
    if s[0] == "'":
        if len(s) < 2 or s[-1] != "'":
            raise ConfigError("line %d: a quote is missing" % n)
        return s[1:-1].replace("''", "'")
    if s[0] in "|>&*!%@`" or s.startswith(("- ", "? ")):
        raise ConfigError("line %d: put this value in quotes" % n)
    if s in ("true", "false", "null", "~"):
        return {"true": True, "false": False}.get(s)
    if re.fullmatch(r"-?(0|[1-9]\d*)", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return s


PAIR = re.compile(r"""("(?:[^"\\]|\\.)*"|'(?:[^']|'')*'|[^\s"'\-\[{#][^:]*?|-[^\s:][^:]*?)\s*:(?:\s+(.*))?$""")


def parse(text):
    lines = []
    for n, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        s = uncomment(raw).rstrip()
        if not s.strip() or s == "---":
            continue
        lead = s[:len(s) - len(s.lstrip())]
        if "\t" in lead:
            raise ConfigError("line %d: indent with spaces, not tabs" % n)
        lines.append((len(lead), s.strip(), n))
    if not lines:
        return {}
    value, rest = block(lines, 0, lines[0][0])
    if rest < len(lines):
        raise ConfigError("line %d: the indentation doesn't line up" % lines[rest][2])
    return value


def block(lines, i, indent):
    """The list or the group of names that starts at line i. Returns it and the first line after it."""
    if lines[i][1] == "-" or lines[i][1].startswith("- "):
        out = []
        while i < len(lines) and lines[i][0] == indent and (lines[i][1] == "-" or lines[i][1].startswith("- ")):
            _, s, n = lines[i]
            item = s[1:].strip()
            if not item:
                if i + 1 < len(lines) and lines[i + 1][0] > indent:
                    value, i = block(lines, i + 1, lines[i + 1][0])
                else:
                    value, i = None, i + 1
            elif item[0] not in "[{" and PAIR.match(item):     # "- name: x": a group whose first line shares the dash's line
                inner = indent + len(s) - len(item)
                lines[i] = (inner, item, n)
                value, i = block(lines, i, inner)
            else:
                value, i = scalar(item, n), i + 1
            out.append(value)
        return out, i
    out = {}
    while i < len(lines) and lines[i][0] == indent:
        _, s, n = lines[i]
        m = PAIR.match(s)
        if not m:
            raise ConfigError('line %d: expected "name: value"' % n)
        key = m.group(1) if m.group(1)[0] not in "\"'" else scalar(m.group(1), n)
        if key in out:
            raise ConfigError('line %d: "%s" is there twice' % (n, key))
        if m.group(2):
            out[key], i = scalar(m.group(2).strip(), n), i + 1
            continue
        i += 1
        deeper = i < len(lines) and (lines[i][0] > indent or lines[i][0] == indent and lines[i][1].startswith("- "))
        if deeper:
            out[key], i = block(lines, i, lines[i][0])
        else:
            out[key] = None
    return out, i


# ---- writing ----
def dump(value, indent=0):
    pad, out = "  " * indent, []
    name = lambda k: k if re.fullmatch(r"[A-Za-z_]\w*", k) and k.lower() not in ("true", "false", "null", "yes", "no", "on", "off", "y", "n") else quote(k)      # noqa: E731
    pairs = value.items() if isinstance(value, dict) else [(None, v) for v in value]
    for k, v in pairs:
        head = pad + ("- " if k is None else name(k) + ":")
        if isinstance(v, (dict, list)) and v:
            inner = dump(v, indent + 1)
            out.append(head + inner[len(pad) + 2:] if k is None else head + "\n" + inner)
        else:
            out.append(head + (" " if k is not None else "") + (quote(v) if isinstance(v, str) else json.dumps(v)) + "\n")
    return "".join(out)


def quote(s):
    """JSON's quoting is also YAML's, as long as the few characters YAML doesn't allow are escaped."""
    return re.sub("[\x7f-\x9f\u2028\u2029\ufeff\ufffe\uffff\ud800-\udfff]", lambda m: "\\u%04x" % ord(m.group()), json.dumps(s, ensure_ascii=False))


def write(path, text):
    """All or nothing, readable only by you. The file before this one is kept as .bak."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".new")
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as fh:
        fh.write(text)
        fh.flush()
        os.fsync(fh.fileno())
    if path.exists():
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    os.replace(new, path)


# ---- the settings themselves ----
WAIT = 300              # seconds a model may take for one answer. A large one on a small computer needs minutes
CONTEXT = 8192          # tokens a model is assumed to hold when you don't say. Small local models are often started with this; set context_tokens to what yours really has
RESERVED = ("you", "an editor", "spark cortex")


def check(c):
    """The settings, tidied and complete. Raises ConfigError in words that say which entry is wrong."""
    if not isinstance(c, dict):
        raise ConfigError("cortex.yaml should look like cortex.example.yaml")
    vault = c.get("vault") or ""
    if not isinstance(vault, str):
        raise ConfigError("vault: should be a folder, like ~/Notes")
    models, seen, given = [], set(), c.get("models") or []
    if not isinstance(given, list) or not all(isinstance(m, dict) for m in given):
        raise ConfigError("models: should be a list, each entry starting with a dash")
    for i, m in enumerate(given, 1):
        name = m.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ConfigError("model %d needs a name (in quotes if it is a number)" % i)
        name = name.strip()
        if name.lower() in seen or name.lower() in RESERVED:
            raise ConfigError('the name "%s" is taken' % name)
        seen.add(name.lower())
        url, cloud = m.get("url"), m.get("cloud") or False
        if not isinstance(url, str) or not re.match(r"https?://[^\s/]", url):
            raise ConfigError('"%s": url should look like http://localhost:11434/v1' % name)
        if not isinstance(cloud, bool):
            raise ConfigError('"%s": cloud is true or false' % name)
        if cloud and not url.startswith("https://"):
            raise ConfigError('"%s": a cloud address starts with https://' % name)
        if m.get("key"):
            raise ConfigError('"%s": don\'t put the key in this file. Put it in an environment variable and its name in key_env' % name)
        for k in ("model", "key_env"):
            if m.get(k) is not None and not isinstance(m[k], str):
                raise ConfigError('"%s": %s should be text (use quotes)' % (name, k))
        if not m.get("model"):
            raise ConfigError('"%s" needs a model' % name)
        out = {**m, "name": name, "url": url.rstrip("/"), "cloud": cloud}
        for k, usual, least in (("context_tokens", CONTEXT, 1024), ("wait", WAIT, 1)):            # below 1024 the front door alone doesn't fit
            v = m.get(k) or usual
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v < least:
                raise ConfigError('"%s": %s should be a number, %d or more' % (name, k, least))
            out[k] = v
        models.append(out)
    return {"vault": vault, "models": models}


def read(path):
    """The file as it is, before `check`. Empty when there is none."""
    path = Path(path)
    if not path.exists():
        return {}
    try:
        c = parse(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, OSError):
        raise ConfigError("%s can't be read as text" % path) from None
    if not isinstance(c, dict):
        raise ConfigError("cortex.yaml should look like cortex.example.yaml")
    return c


def save(path, c):
    write(path, TOP + dump({k: v for k, v in c.items() if v not in (None, "", {}, [])}))
