"""A big made-up homelab: with the small workshop of demo.py it makes 180 memories in six arms, to see what a full Cortex looks like.

Every line is one note: kind | title | what it says | the notes it links to. Nobody and nothing in it is real."""
import re

KINDS = {"p": "project", "h": "howto", "r": "reference", "n": "note", "i": "idea", "!": "rule"}
WRITERS = ("You", "Cloud model", "Local model", "Tiny model")

ARMS = {
    "ai": """
r|Model shelf|Which local model does what: a small one for chat, a big one for code, one that sees.|gpu-memory-budget prompt-library home-server
r|GPU memory budget|24 GB: 17 for the model, 4 for its context, the rest stays free for the desktop.|model-shelf context-window quantization
r|Context window|How much a model can hold at once. Long talks go to the archive, not into the prompt.|session-handoff gpu-memory-budget
r|Quantization|Four bits is the sweet spot: half the memory, answers that read the same.|model-shelf eval-set
h|Session handoff|The next model reads the rules, the matching notes and the talk, word for word.|context-window memory-rules model-shelf
r|Prompt library|Prompts that earned their place. Each one has a date and a reason.|plain-answers eval-set code-review-agent
p|Eval set|Forty questions with known answers. A new model has to beat the old one before it moves in.|model-shelf quantization speculative-decoding
r|Embedding index|Turns notes into numbers so search finds meaning. Rebuilt every night.|nightly-jobs search-tuning
n|Search tuning|Words first, meaning second. Mixing both beat either one alone.|embedding-index eval-set
p|Voice assistant|Listens for its name, answers out loud, never leaves the house.|wake-word speech-to-text text-to-speech mic-array
r|Wake word|Two syllables, rarely said by accident. False alarms: one a day.|voice-assistant mic-array
r|Speech to text|The medium model keeps up with talking and gets part numbers right.|voice-assistant gpu-memory-budget
r|Text to speech|One calm voice for everything. Numbers are spelled out before it speaks.|voice-assistant plain-answers
p|Code review agent|Reads every change before a person does. It asks, it never merges.|prompt-library git-server agents-ask-first
r|Tool calling|The model may look things up and write notes. Anything with a motor needs a yes.|agents-ask-first mcp-server home-automation
r|MCP server|One door for every agent to the same notes.|tool-calling session-handoff reverse-proxy
n|Speculative decoding|A tiny model guesses ahead, the big one checks. Almost twice as fast on code.|model-shelf gpu-memory-budget
i|Fine tune on notes|Teach a small model the tone of the workshop notes. Not before the eval set is done.|eval-set prompt-library
p|Camera captions|A model that sees describes what the bird camera caught.|bird-camera model-shelf
h|Swap the model|Load the new one beside the old one, run the questions, switch the name, keep the old one a week.|eval-set model-shelf reverse-proxy
n|Batch size|Eight requests at once is fine. Nine makes everyone wait.|gpu-memory-budget nightly-jobs
r|Token costs|What the cloud used to cost, and what the power bill says now.|power-budget model-shelf
i|Print failure watcher|A model looks at the printer camera every minute and stops spaghetti.|printer camera-captions never-print-unattended
r|Temperature setting|Low for facts, higher for names and ideas.|prompt-library
n|Hallucinated part numbers|It invented a relay once. Now it has to quote the drawer list.|parts-drawer tool-calling
p|Reading list summarizer|Turns saved articles into five lines each, every Sunday.|nightly-jobs prompt-library
h|Local model won't start|Nine times of ten another program holds the memory. Look there first.|gpu-memory-budget home-server
""",
    "home": """
r|Server rack|Twelve units in the closet: switch, home server, storage box, battery.|home-server network-switch storage-pool battery-backup
r|Network map|What is plugged in where, and which wall socket it comes out of.|network-switch access-points vlan-plan
r|Network switch|24 ports, 8 with power for cameras and access points.|network-map vlan-plan server-rack
r|VLAN plan|Computers, gadgets and guests each get their own network. Gadgets can't start a talk.|network-switch firewall-rules guest-network
r|Firewall rules|Nothing comes in. Gadgets only reach the home server.|vlan-plan vpn-tunnel
p|VPN tunnel|Phone to home from anywhere, one key per device.|firewall-rules dns-filter
r|DNS filter|Blocks trackers for the whole house. The allow list is short.|network-map home-server
r|Access points|Two, one per floor, on channels that don't fight.|network-map channel-survey
n|Channel survey|The microwave ruins one channel at dinner time.|access-points
r|Guest network|Internet only, new password every season, code on the fridge.|vlan-plan access-points
r|Storage pool|Four disks, any one may die. Checked for silent errors every month.|disk-health backups server-rack
h|Disk health|Read the numbers on the first of the month. Two bad sectors means order a new disk.|storage-pool ask-before-buying
h|Restore drill|Pick one file, get it back, write down how long it took.|backups storage-pool
r|Reverse proxy|One address for every service, with a padlock.|home-server certificate-renewal
h|Certificate renewal|Runs by itself. If the padlock turns red, the clock is wrong.|reverse-proxy time-server
r|Time server|Everything asks the home server what time it is.|home-server nightly-jobs
r|Nightly jobs|Backup at 2, index at 3, updates at 4 on Sundays.|backups embedding-index update-window
!|Update window|Updates only Sunday morning, one machine at a time, backup first.|nightly-jobs backups
r|Battery backup|Ten minutes of power, then a clean shutdown.|server-rack power-budget
r|Power budget|The rack draws 140 watts at rest. The old server alone drew 200.|server-rack battery-backup energy-dashboard
p|Home automation|Lights, blinds and heat follow the house, not an app.|home-server motion-sensors scene-list
r|Scene list|Morning, work, film, night. Four are enough.|home-automation led-strips
p|Energy dashboard|Which plug eats what. The dryer won.|power-budget smart-plugs
p|Photo archive|Every picture twice, sorted by year, found by what is on it.|storage-pool camera-captions backups
p|Media shelf|Films and music from the storage pool, on any screen in the house.|storage-pool network-map
r|Git server|Every project and every config lives here, with its history.|home-server backups code-review-agent
r|Container list|What runs on the home server, and what it needs.|home-server reverse-proxy update-window
""",
    "builds": """
r|Slicer profiles|Draft, normal, strong. Everything else is a copy of these.|printer filament first-layer
h|First layer|Clean plate, slow, a little squish. Everything else forgives you.|level-the-bed printer slicer-profiles
r|Nozzle sizes|0.4 for almost all, 0.6 for big brackets, 0.2 for small text.|printer parts-drawer slicer-profiles
h|Dry the filament|Six hours warm. PETG sings when it is wet.|filament filament-dryer
p|Filament dryer|An old food dryer with printed rings.|filament dry-the-filament
r|Tolerance test|0.2 mm slides, 0.1 mm presses in, 0.3 mm rattles.|slicer-profiles heat-set-inserts
h|Heat set inserts|Soldering iron, slow, straight down. Stop just before flush.|soldering-station tolerance-test enclosure-design
p|Drawer grid|A 42 mm grid for every drawer. Bins move, order stays.|parts-drawer label-system tolerance-test
p|Label system|Two colors, one line, readable from three steps away.|drawer-grid label-the-hoses nozzle-sizes
r|Enclosure design|Round corners, screws from below, holes where the heat is.|heat-set-inserts sensor-node tolerance-test
p|Desk cable tray|Hangs under the desk and holds the whole tangle.|slicer-profiles desk-build
p|Desk build|Oak top, steel legs, one cable in, everything behind.|workbench-height desk-cable-tray wood-finish
r|Wood finish|Three thin coats of oil. The fourth only makes it sticky.|desk-build sanding-order
h|Sanding order|80, 120, 180, then stop. Finer closes the wood.|wood-finish
p|Tool wall|French cleats. Every tool has a printed holder with its outline.|drawer-grid workshop-map
r|Workshop map|What hangs, stands and hides where.|tool-wall parts-drawer
p|Lamp shade|Printed in one piece, thin enough to glow.|led-strips slicer-profiles
p|Orb stand|A round glass display on a printed foot with a warm ring of light.|led-strips microcontroller-notes enclosure-design
i|Modular shelf pins|One pin that fits every shelf in the house.|plant-shelf tolerance-test
r|Glue chart|What sticks to what. Nothing sticks to the black plastic.|filament
h|Support free printing|Turn the part before adding supports. 45 degrees is free.|slicer-profiles enclosure-design
r|CAD shortcuts|Sketch, name every size, then extrude.|enclosure-design drawer-grid
p|Robot arm|Six joints, printed gears, slower than a person and twice as patient.|servo-notes motor-driver tolerance-test
r|Thread inserts chart|Hole size for every insert, measured, not copied.|heat-set-inserts tolerance-test
p|Seed tray|Forty cells, a lid that clips, a slot for the name.|plant-shelf label-system
r|Bolt sizes|M3 for printed parts, M5 for shelves, nothing else in the drawer.|heat-set-inserts parts-drawer
""",
    "electronics": """
r|Microcontroller notes|Which board for what, and which pins bite at startup.|sensor-node firmware-updates pinout-cards
p|Sensor node|Temperature, humidity, light. A coin cell lasts a year.|microcontroller-notes deep-sleep enclosure-design
h|Deep sleep|Wake, measure, send, sleep. Awake for 80 thousandths of a second.|sensor-node battery-notes
r|Battery notes|Real capacity is 80 percent of the label, less in the cold.|deep-sleep charger-board
r|Charger board|Set the current with one resistor before the first charge.|battery-notes parts-drawer
r|Pinout cards|One printed card per board, taped inside the drawer.|microcontroller-notes label-system
h|Firmware updates|Over the air, one node first, the rest a day later.|sensor-node git-server update-window
r|LED strips|5 V up to two meters, 12 V beyond that. Feed both ends.|power-supply-notes level-shifter
r|Level shifter|3.3 V boards need one to talk to 5 V lights without flicker.|led-strips microcontroller-notes
r|Power supply notes|Add up the amps, then take half again.|led-strips fuse-chart
r|Fuse chart|Which fuse for which wire. The fuse protects the wire, not you.|wire-gauge power-supply-notes
r|Wire gauge|18 for lights, 22 for signals, 14 for anything that gets warm.|fuse-chart crimping
h|Crimping|Strip 6 mm, twist nothing, pull hard. If it moves, do it again.|wire-gauge connector-kit
r|Connector kit|Three families are enough: two pins, four pins, power.|crimping parts-drawer
r|Soldering station|350 degrees for most, 380 for thick ground planes.|flux-first parts-drawer
h|Flux first|More flux, less heat. Most bad joints are dry joints.|soldering-station
p|Bird camera|Looks at the feeder and saves only frames with a bird.|camera-captions network-switch
p|Mic array|Four microphones in a ring hear across the room.|voice-assistant wake-word
r|Motion sensors|Radar sees people who sit still, infrared doesn't.|home-automation sensor-node
r|Smart plugs|Local ones only. If it needs an account it goes back.|energy-dashboard firewall-rules
r|Servo notes|They jitter when the supply sags. Give them their own.|power-supply-notes robot-arm
r|Motor driver|Quiet mode for the desk, strong mode for the arm.|robot-arm heat-sinks
n|Heat sinks|Too hot to touch for five seconds means add one.|motor-driver enclosure-design
r|Multimeter habits|Check the meter on something live before you trust a zero.|bench-lamp power-supply-notes
p|Weather mast|Wind, rain and sun on the shed roof, one cable down.|sensor-node network-map
r|Radio modules|The long range ones cross the whole valley on a coin cell.|sensor-node antenna-notes
r|Antenna notes|Height beats power. Keep it away from metal.|radio-modules weather-mast
""",
    "rules": """
!|Agents ask first|Reading is free. Buying, deleting and anything with a motor needs a yes.|ask-before-buying tool-calling
!|One change at a time|Change one thing, test it, write it down. Two changes hide each other.|debug-order change-log
!|Never delete|Move it to the archive with a date. Disk space is cheaper than regret.|backups change-log
h|Memory rules|One fact per note, a clear title, a link to what it belongs to.|plain-answers note-template
h|Note template|What it is, what was decided, why, and what is still open.|memory-rules
h|Debug order|Power, cable, settings, code. In that order, every time.|one-change-at-a-time multimeter-habits
h|Change log|Date, what, why, how to undo it. One line is enough.|one-change-at-a-time never-delete
h|Before you print|Plate clean, filament dry, first layer watched, somebody home.|never-print-unattended first-layer dry-the-filament
h|Before you order|Look in the drawer, look in the closet, then compare two prices.|ask-before-buying parts-drawer
h|New machine checklist|Name it, map it, back it up, put it on the right network.|network-map vlan-plan backups
h|Project kickoff|One sentence, one drawing, one date. Then buy things.|project-finish before-you-order
h|Project finish|Label it, photograph it, write the note, put the tools back.|project-kickoff label-system note-template
h|Safe soldering|Fan on, glasses on, iron back in its stand.|soldering-station workshop-safety
h|Workshop safety|Where the extinguisher hangs and how the main switch works.|safe-soldering battery-safety
h|Battery safety|Charge on stone, never overnight, never swollen.|battery-notes workshop-safety
h|Password rules|Long, unique, in the manager. Never in a note.|memory-rules firewall-rules
h|Naming things|Lower case, what it is, then where it is.|new-machine-checklist git-server
h|Commit messages|Say why. The change itself shows what.|git-server change-log
h|Rollback plan|Know the way back before you go forward.|change-log swap-the-model update-window
h|Test before you trust|A backup nobody restored is a hope.|restore-drill eval-set
h|Weekly review|Sunday coffee: close what is done, pick three things.|this-week project-finish
h|Quiet hours|No printers, no fans, no announcements after ten.|home-automation printer
h|Measure twice|Measure, write it down, measure again, cut.|tolerance-test sanding-order
h|Units|Inches for wood, millimeters for prints. Never both on one drawing.|plain-answers cad-shortcuts
h|Borrowed tools|Name and date on tape. Back within a month.|tool-wall label-system
h|When it breaks|Stop, take a picture, write down the last thing you did.|debug-order rollback-plan
h|Share a project|Remove names, places and keys. Then check again.|git-server password-rules
""",
}
TALKS = """
Wake word tuning|It wakes up when the radio is on.|Two syllables that never come up in songs fixed it. The note has the settings.|wake-word voice-assistant
Slow upstairs|Upstairs is slow at dinner time.|That is the microwave on the same channel. I moved the upper access point.|channel-survey access-points
Which model for code|Can the small model review code?|It misses too much. The big one found 31 of 40, the small one 17.|eval-set code-review-agent
Rack noise|The closet hums at night.|One fan runs at full speed all the time. Two settings, and it is quiet.|server-rack quiet-hours
Sagging bookshelf|Can printed pins hold books?|Yes, lying flat with four walls. Standing up they split.|modular-shelf-pins filament
LED flicker|The desk lights flicker when dim.|The board speaks 3.3 volts and the strip wants 5. A level shifter goes between.|level-shifter led-strips
Disk with two bad sectors|Do I have to replace it now?|Order today, swap when it arrives. The pool survives one disk, not two.|disk-health storage-pool
Orb stand light|The ring is too bright at night.|It follows the night scene now and stays at five percent.|orb-stand scene-list
Robot arm jitter|The elbow shakes when it lifts.|All motors share one supply and it sags. The elbow needs its own.|servo-notes robot-arm
Printer camera idea|Could a model stop a failed print?|One look per minute is enough to catch it. I wrote the idea down.|print-failure-watcher printer
Guest network code|Visitors keep asking for the password.|There is a code on the fridge now. It changes every season.|guest-network
Coin cell math|How long will the garden sensor last?|One message every ten minutes gives about a year. Every minute, six weeks.|deep-sleep sensor-node
Tidy the drawers|Where do the relays go?|Third row, blue bins. The label says 5 V so nobody mixes them up.|drawer-grid parts-drawer
Restore test in spring|Get one photo back from last month.|Done in four minutes from the closet disk. Written into the drill note.|restore-drill backups
Name for the new board|What do we call it?|garden-sensor-2. What it is, then where it is.|naming-things sensor-node
"""
# title of the note, why, the text before
BEFORE = (("model-shelf", "", "One big model for everything."), ("network-map", "", "Everything on one network."), ("slicer-profiles", "", "Eleven profiles, nobody knows which."), ("wake-word", "", "One syllable. It woke up all day."),
          ("led-strips", "", "5 V for everything."), ("power-budget", "", "The old server draws 200 watts."), ("prompt-library", "", "Sixty prompts, most never used."), ("eval-set", "", "Ten questions."))


def slug(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def notes():
    """[days ago, who wrote it, name, type, tags, description, text], like demo.NOTES"""
    out = []
    for arm, (tag, lines) in enumerate(ARMS.items()):
        for i, line in enumerate(lines.strip().splitlines()):
            kind, title, says, links = line.split("|")
            to = ["[[%s]]" % x for x in links.split()]
            text = "# %s\n\n%s\n\nGoes with %s." % (title, says, " and ".join(", ".join(to).rsplit(", ", 1)))
            out.append((3 + (i * 53 + arm * 37) % 300, WRITERS[(i + arm) % 4], slug(title), KINDS[kind], tag, says.replace("[[", "").replace("]]", ""), text))
    return out


def talks():
    """{id: (title, turns)}, like demo.TALK"""
    out = {}
    for i, line in enumerate(TALKS.strip().splitlines()):
        title, asked, said, used = line.split("|")
        days = 6 + i * 13
        out[slug(title)] = (title, [(days, "you", "You", asked, ()), (days, "agent", WRITERS[1 + i % 3], said, tuple(used.split()))])
    return out


def earlier():
    """Older versions for the archive, like demo.EARLIER"""
    return [(11 + i * 9, WRITERS[1 + i % 3], "changed", key, why, "reference", "# %s\n\n%s" % (key.replace("-", " ").capitalize(), text)) for i, (key, why, text) in enumerate(BEFORE)]
