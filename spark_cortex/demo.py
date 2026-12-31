"""A made-up workshop to look around in. Nobody in it exists. It is written to a temporary folder and gone when you stop the demo.

The two models are actors: small scripts that really use the shared notes through the same tools a real model gets, and only quote them."""
import json
import re
import time
from pathlib import Path

from . import Problem, config, files, galaxy, notes
from .vault import ARCHIVE, TRAIL

CLOUD, LOCAL, TINY = "Cloud model", "Local model", "Tiny model"
MODELS = [{"name": n, "url": "http://localhost:9/v1", "model": "pretend", "cloud": False, "context_tokens": c, "wait": config.WAIT} for n, c in ((LOCAL, config.CONTEXT), (TINY, 4096))]
DAY = 86400

# days ago, who wrote it, name, type, tags, description, text
NOTES = [
    (210, "You", "never-print-unattended", "rule", "printer safety", "No print runs while nobody is home. Pause it or wait.", "# Never print while nobody is home\n\nNo print runs while nobody is home. Pause it or wait. The smoke sensor in the workshop is a backup, not a plan.\n\nSee [[printer]]."),
    (205, "You", "ask-before-buying", "rule", "money", "Check [[parts-drawer]] first, then ask. Never order anything on your own.", "# Ask before buying\n\nCheck [[parts-drawer]] first. If we don't have it, say what it costs and wait for a yes."),
    (180, "You", "plain-answers", "rule", "writing", "Answer first, then the reason. Short sentences, inches, no jargon.", "# Plain answers\n\nAnswer first, then the reason. Short sentences. Measurements in inches."),
    (2, LOCAL, "this-week", "now", "", "Finishing the plant shelf. Waiting for the grow light, due Thursday.", "# This week\n\n- [x] Shelf brackets printed\n- [x] Pump tested, see [[watering-pump]]\n- [ ] Grow light arrives Thursday\n- [ ] Wire the timer\n\nPart of [[plant-shelf]]."),
    (60, "You", "plant-shelf", "project", "garden electronics", "A three-tier shelf by the south window that waters itself.", "# Plant shelf\n\nThree tiers, 36 in wide, by the south window. It waters itself twice a day.\n\n## Decided\n\n- Brackets in PETG, because PLA softens in the sun. See [[filament]]\n- One pump, three hoses. See [[watering-pump]]\n- No cloud timer. The home server does it, see [[home-server]]\n\n## Open\n\n- Where to hide the cable"),
    (40, CLOUD, "watering-pump", "reference", "garden electronics", "5 V pump, 0.4 A. 20 seconds waters all three tiers.", "# Watering pump\n\n| What | Value |\n|---|---|\n| Voltage | 5 V |\n| Current | 0.4 A |\n| Run time | 20 seconds, twice a day |\n\nIt must never run dry: the float switch cuts the power. Used in [[plant-shelf]]."),
    (120, "You", "printer", "reference", "printer", "The workshop 3D printer: 10 in bed, 0.4 mm nozzle, needs leveling after every move.", "# Printer\n\n10 in bed, 0.4 mm nozzle. Level it after every move: [[level-the-bed]].\n\n- Spare nozzles are in [[parts-drawer]]\n- What it likes to print with: [[filament]]"),
    (30, LOCAL, "level-the-bed", "howto", "printer", "Heat it first, then level corner by corner. Takes five minutes.", "# Level the bed\n\n1. Heat the bed to 140 °F and wait five minutes. A cold bed has another shape\n2. Home the printer, then switch the motors off\n3. Slide a sheet of paper under the nozzle at each corner. It should just drag\n4. Go around twice\n\n> The left rear screw works itself loose. Check it first.\n\nFor the [[printer]]."),
    (55, CLOUD, "filament", "reference", "printer materials", "PETG for anything in the sun or near heat, PLA for everything else.", "# Filament\n\n- **PETG**: brackets, outdoor parts, anything near a window\n- **PLA**: boxes, toys, test fits\n\nKeep it dry. A spool that crackles needs six hours in the dryer."),
    (18, LOCAL, "parts-drawer", "reference", "electronics", "What is in the drawer: nozzles, relays, a spare pump, float switches.", "# Parts drawer\n\n| Part | How many |\n|---|---|\n| 0.4 mm nozzles | 3 |\n| 5 V relays | 4 |\n| Float switches | 2 |\n| Spare pump | 1 |\n\nLook here before anything is ordered: [[ask-before-buying]]."),
    (90, "You", "home-server", "reference", "server", "The small computer under the desk. Runs backups, the timer and the models.", "# Home server\n\nThe small computer under the desk. It runs:\n\n- the nightly backup, see [[backups]]\n- the watering timer for the [[plant-shelf]]\n- the local AI models\n\nRestart it only in the morning, after the backup is done."),
    (12, LOCAL, "backups", "howto", "server", "Every night at 2 AM to two disks. How to get one file back.", "# Backups\n\nEvery night at 2 AM, to the disk in the [[home-server]] and to the one in the closet.\n\n## Get a file back\n\n```\nrestore --from closet --date yesterday photos/shelf.jpg\n```\n\nTested on the first Sunday of every month."),
    (150, CLOUD, "backups-old", "reference", "server", "One disk, once a week.", "# Backups, the old way\n\nOne disk, once a week, started by hand. Forgotten more often than not."),
    (75, "You", "bench-lamp", "howto", "electronics", "It flickers when the foot switch is dirty. Clean the contacts.", "# Bench lamp\n\nIt flickers when the foot switch is dirty. Unplug it, open the four screws, clean the contacts."),
    (25, TINY, "label-the-hoses", "idea", "garden", "Print small numbered clips so the three hoses can't be mixed up.", "# Label the hoses\n\nPrint small numbered clips so the three hoses can't be mixed up. For the [[plant-shelf]]."),
    (5, "You", "workbench-height", "note", "furniture", "36 in is right for standing, 29 in for the stool.", "# Workbench height\n\n36 in is right for standing work, 29 in when using the stool. Tried both for a week."),
]
REPLACES = {"backups": "backups-old"}
# days ago, who, what, note, why, the text before
EARLIER = [
    (30, LOCAL, "changed", "level-the-bed", "", "howto", "# Level the bed\n\nSlide a sheet of paper under the nozzle at each corner. It should just drag."),
    (18, LOCAL, "changed", "parts-drawer", "", "reference", "# Parts drawer\n\n| Part | How many |\n|---|---|\n| 0.4 mm nozzles | 5 |\n| 5 V relays | 4 |\n| Spare pump | 1 |"),
    (9, "You", "retired", "cloud-timer", "The home server does this now", "reference", "# Cloud timer\n\nThe watering timer app. It stopped working whenever the internet was down."),
    (2, LOCAL, "changed", "this-week", "", "now", "# This week\n\n- [ ] Shelf brackets printed\n- [ ] Pump tested"),
]
# days ago, who, by, text, notes used
TALK = {"main": ("Main session", [
    (55, "you", "You", "The shelf brackets by the window went soft and sagged. What happened?", ()),
    (55, "agent", CLOUD, "They are PLA, and PLA softens in direct sun. Print them again in PETG. I saved that under filament, so we don't make this mistake twice.", ("filament",)),
    (40, "you", "You", "How long does the pump need to run?", ()),
    (40, "agent", CLOUD, "20 seconds waters all three tiers. It draws 0.4 A at 5 V, so one of the small relays can switch it. I made a note about the pump.", ("watering-pump",)),
    (31, "you", "You", "I'm cancelling the cloud subscription. From now on we use the model on the home server.", ()),
    (31, "switch", LOCAL, "%s took over from %s" % (LOCAL, CLOUD), ()),
    (31, "agent", LOCAL, "I have your rules, your notes and this whole conversation. We were on the plant shelf: PETG brackets, one pump, 20 seconds twice a day.", ("plant-shelf",)),
    (30, "you", "You", "First layer won't stick on the left side.", ()),
    (30, "agent", LOCAL, "Check the left rear screw first, it works itself loose. Then level with the bed hot, not cold. I added both to the leveling note.", ("level-the-bed",)),
    (2, "you", "You", "What's left on the shelf?", ()),
    (2, "agent", LOCAL, "Two things: the grow light, due Thursday, and wiring the timer. Brackets and pump are done.", ("this-week", "plant-shelf")),
]), "bench-lamp-repair": ("Bench lamp repair", [
    (75, "you", "You", "The bench lamp flickers again.", ()),
    (75, "agent", CLOUD, "Does it change when you touch the foot switch?", ()),
    (75, "you", "You", "Yes!", ()),
    (75, "agent", CLOUD, "Then the switch contacts are dirty. Unplug it, open the four screws and clean them.", ()),
]), "backup-plan": ("Backup plan", [
    (12, "you", "You", "The weekly backup was forgotten three times. Make a better plan.", ()),
    (12, "agent", LOCAL, "Every night at 2 AM, by itself, to two disks. The old note stays, marked as replaced.", ("backups",)),
])}


def fill(data, dense=False):
    """Writes the workshop to an empty folder, before the vault is opened there. dense: with the big homelab of galaxy.py around it."""
    cards, before, talks = NOTES, EARLIER, TALK
    if dense:
        cards, before, talks = NOTES + galaxy.notes(), EARLIER + galaxy.earlier(), {**TALK, **galaxy.talks()}
    vault, now = Path(data) / "vault", time.time()
    old = vault / ARCHIVE
    old.mkdir(parents=True)
    text = lambda by, days, kind, tags, about, body: notes.change(body + "\n", {"description": about or None, "type": kind, "tags": tags.split() or None, "by": by, "updated": files.now(now - days * DAY)})        # noqa: E731
    for days, by, key, kind, tags, about, body in cards:
        raw = text(by, days, kind, tags, about, body)
        (vault / (key + ".md")).write_text(notes.change(raw, {"replaces": [REPLACES[key]]}) if key in REPLACES else raw, encoding="utf-8")
    lines = []
    for days, by, did, key, why, kind, body in before:
        at = now - days * DAY
        kept = "%s.%s.md" % (key, time.strftime("%Y%m%d-%H%M%S", time.gmtime(at)))
        (old / kept).write_text(text("You", days + 20, kind, "", "", body), encoding="utf-8")
        lines.append({"at": files.now(at), "by": by, "did": did, "note": key, "kept": kept, "why": why})
    (old / TRAIL).write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    talk = Path(data) / "sessions"
    talk.mkdir()
    for id, (title, turns) in talks.items():
        out = [{"session": id, "title": title, "at": files.now(now - turns[0][0] * DAY)}]
        for i, (days, who, by, said, used) in enumerate(turns):
            out.append({"at": files.now(now - days * DAY + i * 40), "who": who, "by": by, "text": said, **({"used": used} if used else {})})
        (talk / (id + ".jsonl")).write_text("".join(json.dumps(x) + "\n" for x in out), encoding="utf-8")


class Actor:
    """Plays the model. It looks things up with the real tools and reads them out."""

    def __init__(self, cortex, pace=.9):
        self.cortex, self.pace = cortex, pace

    def answer(self, conf, messages, use):
        asked = messages[-1]["content"].split("\n\n")[-1].strip()
        time.sleep(self.pace)
        m = re.match(r"(?i)(?:please\s+)?(?:remember|save|note)(?:\s+that|\s+this)?\s*[:,]?\s+(.+)", asked, re.S)
        if m:
            fact = m.group(1).strip()
            title = " ".join(fact.split()[:6]).rstrip(".,;:!?")
            try:
                key = use("save_note", {"title": title, "text": fact, "type": "note"})[len("Saved as "):-1]
            except Problem as e:
                return "I couldn't save that: %s" % e
            return "Saved as [[%s]]. Switch to another model and ask it: it reads the same notes." % key
        hits = [h for h in self.cortex.vault.search(asked, 5) if not h["replaced_by"]]
        if hits:
            got = use("card", {"name": hits[0]["key"]}).split("\n\n", 1)[1]
            text = re.sub(r"\A# .*\n+", "", got).strip()
            if conf["name"] == TINY:
                text = hits[0]["description"]
            return "From [[%s]]:\n\n%s" % (hits[0]["key"], text)
        said = self.cortex.sessions.recall(asked, 5)
        said = [s for s in said if s["who"] == "agent"]
        if said:
            return "Nothing in the notes, but %s said this on %s: %s" % (said[0]["by"], said[0]["at"][:10], re.sub("[\2\3]", "", said[0]["bit"]))
        return "This is the demo, so I'm a script that only reads out the notes, and none of them match. Try: How do I level the bed? Or: Remember that the ladder is in the garage."
