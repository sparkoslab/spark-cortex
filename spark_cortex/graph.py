"""3D neural star-web layout for Spark Cortex: every node is a real vault note,
session, or archived revision; every edge is a real [[wikilink]], shared topic,
or chronological neighbor inside the same cluster."""
from collections import Counter, defaultdict
import hashlib
import math
import random
import re
import tempfile
import threading
import time

from . import Problem

WORD = re.compile(r"[a-z0-9]{3,}")
STOP = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "you", "your", "all", "can", "will",
    "one", "two", "three", "when", "what", "how", "why", "who", "into", "out",
    "about", "more", "also", "only", "then", "than", "them", "they", "their",
    "see", "use", "used", "using", "file", "note", "notes", "rule", "rules",
}


def _arm(arm, u):
    """A point on one of the six arms. u: 0 at the core, 1 at the tip."""
    a = 0.35 + arm * math.tau / 6 + 3.3 * u
    r = 0.07 + 1.43 * u ** 1.12
    return [round(math.cos(a) * r, 4), round(0.13 * u * math.sin(4.0 * u + arm * 2.1), 4), round(math.sin(a) * r, 4)]


# one arm each; a tag with the id puts a note on that arm, otherwise its words decide
LOBES = [
    ("ai", "Local AI & Models", "AI", _arm(0, 0.55), "model models llm agent local cloud tiny session handoff mcp context token memory prompt"),
    ("home", "Home Lab & Server", "Home", _arm(1, 0.55), "server home backup backups disk closet timer nightly restore system network lan"),
    ("builds", "3D Printing & Builds", "Builds", _arm(2, 0.55), "printer print filament petg pla nozzle bed level brackets shelf workbench furniture"),
    ("electronics", "Electronics & Sensors", "Hardware", _arm(3, 0.55), "pump relay relays float switch lamp voltage current wire wiring sensor electronics drawer parts"),
    ("rules", "Rules & Guides", "Rules", _arm(4, 0.55), "rule rules safety guide howto never always plain answers buying check unattended"),
    ("archive", "Sessions & Archive", "Sessions", _arm(5, 0.55), "session conversation retired archive history changed earlier"),
]

LOBE_KEYWORDS = [set(l[4].split()) for l in LOBES]


def _words(text):
    return [w for w in WORD.findall((text or "").lower()) if w not in STOP]


def _pick_lobe(key, kind, tags, title, text):
    if kind in ("session", "archived"):
        return 5
    if kind == "rule":
        return 4
    for i, lobe in enumerate(LOBES):
        if lobe[0] in tags:
            return i
    bag = set(_words(f"{key} {title} {' '.join(tags)} {text[:400]}"))
    scores = [len(bag & kw) for kw in LOBE_KEYWORDS]
    best = max(range(len(scores)), key=lambda i: (scores[i], -i))
    if scores[best] > 0:
        return best
    h = int(hashlib.md5(key.encode("utf-8")).hexdigest()[:6], 16)
    return h % 5


def _parse_ts(val):
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str) and len(val) >= 10:
        try:
            return int(time.mktime(time.strptime(val[:19], "%Y-%m-%dT%H:%M:%S")))
        except ValueError:
            try:
                return int(time.mktime(time.strptime(val[:10], "%Y-%m-%d")))
            except ValueError:
                pass
    return int(time.time())


def _place_nodes(items):
    """The oldest memories sit near the core, the newest at the tips."""
    by_lobe = defaultdict(list)
    for idx, it in enumerate(items):
        by_lobe[it["lobe"]].append(idx)
    pos = {}
    for arm, members in by_lobe.items():
        members.sort(key=lambda i: (items[i]["mtime"], items[i]["id"]))
        n = len(members)
        for rank, i in enumerate(members):
            rng = random.Random("spark-cortex:" + items[i]["id"])
            u = (rank + 0.5) / n
            wide = (0.035 + 0.05 * u) * (1 + min(1.0, n / 300))              # more memories, a wider arm
            x, y, z = _arm(arm, u)
            pos[items[i]["id"]] = (round(x + rng.gauss(0, wide), 4), round(y + rng.gauss(0, wide * 0.7), 4), round(z + rng.gauss(0, wide), 4))
    return pos


_lock = threading.Lock()
_example = None


def current(cortex):
    """The graph of this vault, worked out again only after something changed."""
    cortex.vault.sync()
    rev = (cortex.vault.index.state("rev"), cortex.sessions.index.state("rev"))
    kept = getattr(cortex, "_graph", None)
    if not kept or kept[0] != rev:
        kept = cortex._graph = (rev, build_graph(cortex))
    return kept[1]


def example():
    """The made-up homelab: 180 memories. Written to a temporary folder, read like any vault, kept in memory."""
    global _example
    with _lock:
        if _example is None:
            from .core import Cortex
            with tempfile.TemporaryDirectory(prefix="spark-cortex-galaxy-") as tmp:
                c = Cortex(tmp, "dense")
                try:
                    _example = build_graph(c)
                finally:
                    c.close()
        return _example


def build_graph(cortex):
    cortex.vault.sync()
    items = []
    key_to_idx = {}

    # 1) Live Markdown vault notes
    vault = cortex.vault
    with vault.index.lock:
        bodies = {r["key"]: r["body"] for r in vault.index.rows("SELECT key, body FROM docs WHERE kind='note'")}
        targets, known = defaultdict(list), {}
        for src, target in vault.index.rows("SELECT src, target FROM links"):
            if target not in known:
                try:
                    known[target] = target if target in bodies else vault.find(target)
                except Problem:
                    known[target] = None                         # a link to a note nobody wrote yet
            targets[src].append(known[target])
        listed = vault.list()
    for card in listed:
        body = bodies.get(card["key"], "")
        text = re.sub(r"\[\[([^\]|#]+)[^\]]*\]\]", lambda m: m.group(1).replace("-", " "), re.sub(r"\A\s*# .*\n+", "", body)).strip()
        items.append({
            "id": card["key"],
            "title": card["title"],
            "desc": (card["description"] or text.split("\n", 1)[0])[:150],
            "excerpt": text[:900],
            "lobe": _pick_lobe(card["key"], card["type"], card["tags"], card["title"], body),
            "mtime": _parse_ts(card["updated"]),
            "links": [t for t in targets[card["key"]] if t],
            "words": set(_words(f"{card['title']} {card['description']} {text[:500]}")),
            "size": len(body.encode("utf-8")),
            "kind": card["type"],
        })

    # 2) Eternal sessions as glowing conversation nodes linked to the notes they used
    for sess in cortex.sessions.list():
        sid = "session:" + sess["id"]
        turns = cortex.sessions.turns(sess["id"], limit=40)
        used = []
        snippets = []
        for t in turns[-8:]:
            used.extend(t.get("used") or [])
            if t.get("text"):
                snippets.append(f"{t.get('by', t.get('who', ''))}: {t['text'][:120]}")
        body = "\n".join(snippets[-5:])
        items.append({
            "id": sid,
            "title": f"Session: {sess.get('title') or sess['id']}",
            "desc": f"{sess.get('turns', len(turns))} turns · eternal conversation",
            "excerpt": body[:900],
            "lobe": 5,
            "mtime": _parse_ts(sess.get("updated")),
            "links": list(dict.fromkeys(used)),
            "words": set(_words(f"{sess.get('title', '')} {body}")),
            "size": len(body.encode("utf-8")),
            "kind": "session",
        })

    # 3) Archived revisions (up to 12 most recent) showing never-delete history
    seen_arch = set()
    for tr in cortex.vault.trail()[:12]:
        kept = tr.get("kept") or ""
        if not kept or kept in seen_arch:
            continue
        seen_arch.add(kept)
        aid = "archive:" + kept
        note_key = tr.get("note") or ""
        why = tr.get("why") or tr.get("did") or "archived"
        items.append({
            "id": aid,
            "title": f"Archived: {note_key or kept}",
            "desc": f"{tr.get('did', 'saved')} by {tr.get('by', 'user')} ({why})"[:150],
            "excerpt": f"Previous copy of [[{note_key}]] kept safely in _archive/ ({why}).",
            "lobe": 5,
            "mtime": _parse_ts(tr.get("at")),
            "links": [note_key] if note_key else [],
            "words": set(_words(f"{note_key} {why}")),
            "size": 0,
            "kind": "archived",
        })

    for idx, it in enumerate(items):
        key_to_idx[it["id"]] = idx

    # Build edges: 0=link ([[wikilink]] / session->note / archive->note), 1=topic, 2=time
    edge_set = {}
    def add_edge(a, b, kind):
        if a == b:
            return
        pair = (a, b) if a < b else (b, a)
        if pair not in edge_set or kind < edge_set[pair]:
            edge_set[pair] = kind

    for i, it in enumerate(items):
        for target in it["links"]:
            j = key_to_idx.get(target)
            if j is not None:
                add_edge(i, j, 0)

    df = Counter()
    for it in items:
        for w in it["words"]:
            df[w] += 1

    having = defaultdict(list)
    for i, it in enumerate(items):
        for w in it["words"]:
            if df[w] <= 200:                                     # a word in more notes than that adds under 0.07 and costs most of the time
                having[w].append(i)
    for i, it in enumerate(items):
        score = defaultdict(float)
        for w in sorted(it["words"]):
            for j in having.get(w, ()):
                score[j] += 1.0 / math.sqrt(df[w])
        score.pop(i, None)
        for sc, j in sorted(((sc, j) for j, sc in score.items() if sc >= 0.85), key=lambda x: (-x[0], x[1]))[:3]:
            add_edge(i, j, 1)

    by_lobe = defaultdict(list)
    for i, it in enumerate(items):
        by_lobe[it["lobe"]].append(i)
    for members in by_lobe.values():
        members.sort(key=lambda i: items[i]["mtime"])
        for a, b in zip(members, members[1:]):
            add_edge(a, b, 2)

    edges = [[a, b, k] for (a, b), k in sorted(edge_set.items())]
    deg = Counter()
    for a, b, _ in edges:
        deg[a] += 1
        deg[b] += 1

    pos = _place_nodes(items)
    nodes = []
    for i, it in enumerate(items):
        px, py, pz = pos[it["id"]]
        nodes.append({
            "id": it["id"],
            "t": it["title"],
            "s": it["desc"][:150],
            "l": it["lobe"],
            "x": px,
            "y": py,
            "z": pz,
            "d": deg[i],
            "m": it["mtime"],
        })

    build_hash = hashlib.md5(str(len(nodes)).encode() + str(len(edges)).encode()).hexdigest()[:10]
    return {
        "build": build_hash,
        "nodes": nodes,
        "edges": edges,
        "edge_kinds": ["link", "topic", "time"],
        "lobes": [{"id": l[0], "label": l[1], "short": l[2], "c": l[3]} for l in LOBES],
    }, {it["id"]: it for it in items}
