"""3D neural star-web layout for Spark Cortex: every node is a real vault note,
session, or archived revision; every edge is a real [[wikilink]], shared topic,
or chronological neighbor inside the same cluster."""
from collections import Counter, defaultdict
import hashlib
import math
import random
import re
import time

WIKI = re.compile(r"\[\[([^\]|#]+)")
WORD = re.compile(r"[a-z0-9]{3,}")
STOP = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "you", "your", "all", "can", "will",
    "one", "two", "three", "when", "what", "how", "why", "who", "into", "out",
    "about", "more", "also", "only", "then", "than", "them", "they", "their",
    "see", "use", "used", "using", "file", "note", "notes", "rule", "rules",
}


def _arm(arm, u):
    a = 0.35 + arm * 2.094 + 5.0 * u
    r = 0.07 + 1.48 * (u ** 1.12)
    return [round(math.cos(a) * r, 4), round(0.17 * u * math.sin(5.2 * u + arm * 2.1), 4), round(math.sin(a) * r, 4)]


LOBES = [
    ("ai", "Local AI & Models", "AI", _arm(2, 0.37), "model models llm agent local cloud tiny session handoff mcp context token memory prompt"),
    ("home", "Home Lab & Server", "Home", _arm(1, 0.39), "server home backup backups disk closet timer nightly restore system network lan"),
    ("builds", "3D Printing & Builds", "Builds", _arm(0, 0.42), "printer print filament petg pla nozzle bed level brackets shelf workbench furniture"),
    ("electronics", "Electronics & Sensors", "Hardware", _arm(1, 0.90), "pump relay relays float switch lamp voltage current wire wiring sensor electronics drawer parts"),
    ("rules", "Rules & Guides", "Rules", _arm(2, 0.88), "rule rules safety guide howto never always plain answers buying check unattended"),
    ("archive", "Sessions & Archive", "Sessions", _arm(0, 0.90), "session conversation retired archive history changed earlier"),
]

STRETCH = {
    "builds": (0, 0.05, 0.82),
    "home": (1, 0.05, 0.82),
    "ai": (2, 0.05, 0.80),
    "archive": (0, 0.78, 1.06),
    "electronics": (1, 0.78, 1.06),
    "rules": (2, 0.78, 1.06),
}

LOBE_KEYWORDS = [set(l[4].split()) for l in LOBES]


def _words(text):
    return [w for w in WORD.findall((text or "").lower()) if w not in STOP]


def _pick_lobe(key, kind, tags, title, text):
    if kind in ("session", "archived"):
        return 5
    if kind == "rule":
        return 4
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
    by_lobe = defaultdict(list)
    for idx, it in enumerate(items):
        by_lobe[it["lobe"]].append(idx)

    pos = {}
    for lidx, members in by_lobe.items():
        lobe_id = LOBES[lidx][0]
        cx, cy, cz = LOBES[lidx][3]
        members_sorted = sorted(members, key=lambda i: items[i]["mtime"])
        n = max(1, len(members_sorted))
        for rank, i in enumerate(members_sorted):
            it = items[i]
            rng = random.Random("spark-cortex:" + it["id"])
            if lobe_id in STRETCH:
                arm_i, u0, u1 = STRETCH[lobe_id]
                u = u0 + (u1 - u0) * ((rank + 0.5) / n)
                bx, by, bz = _arm(arm_i, u)
                spread = 0.14
            else:
                bx, by, bz = cx, cy, cz
                spread = 0.22
            px = round(bx + rng.gauss(0, spread), 4)
            py = round(by + rng.gauss(0, spread * 0.55), 4)
            pz = round(bz + rng.gauss(0, spread), 4)
            pos[it["id"]] = (px, py, pz)
    return pos


def build_graph(cortex):
    cortex.vault.sync()
    items = []
    key_to_idx = {}

    # 1) Live Markdown vault notes
    for meta in cortex.vault.list():
        card = cortex.vault.card(meta["key"])
        raw = card.get("text", "")
        title = card.get("title") or meta["key"]
        desc = card.get("description") or ""
        tags = card.get("tags") or []
        kind = card.get("type") or "note"
        lobe = _pick_lobe(meta["key"], kind, tags, title, raw)
        items.append({
            "id": meta["key"],
            "title": title,
            "desc": desc or raw.splitlines()[0].lstrip("# ").strip()[:150],
            "excerpt": raw[:900],
            "lobe": lobe,
            "mtime": _parse_ts(card.get("updated")),
            "links": [m.strip().lower().replace(" ", "-") for m in WIKI.findall(raw)],
            "words": set(_words(f"{title} {desc} {raw[:500]}")),
            "size": len(raw.encode("utf-8")),
            "kind": kind,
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

    for i, a in enumerate(items):
        scored = []
        for j, b in enumerate(items):
            if i == j:
                continue
            shared = a["words"] & b["words"]
            if not shared:
                continue
            sc = sum(1.0 / math.sqrt(max(1, df[w])) for w in shared)
            if sc >= 0.85:
                scored.append((sc, j))
        scored.sort(reverse=True)
        for _, j in scored[:3]:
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
