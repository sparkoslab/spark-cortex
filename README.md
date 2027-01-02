# Spark Cortex

[![License: free for personal use](https://img.shields.io/badge/license-PolyForm_Noncommercial_1.0.0-blue)](LICENSE) [![Commercial use: paid license](https://img.shields.io/badge/commercial_use-paid_license-orange)](COMMERCIAL_LICENSE.md)

One memory for every AI model you use. Your notes and your conversations are plain files on your own disk. Switch models, or cancel one, and the next one carries on where the last one stopped.

With models at home it works offline. Cloud models are optional, and off until you add one: [what they would get](#privacy).

![The 3D view: 180 linked memories on six arms](docs/galaxy.jpg)

## Try it in three commands

You need Python 3.9 or newer, and git. No model, no account, nothing to install.

```bash
git clone https://github.com/sparkoslab/spark-cortex
cd spark-cortex
python3 -m spark_cortex --demo
```

Open <http://localhost:8338>. You get a made-up workshop with 16 notes and three conversations. For the galaxy in the picture, start it with `--dense-demo`: the same workshop in a whole homelab of 180 linked memories. Then try this:

1. Open **Conversations** and write: *Remember that the ladder is in the garage*
2. Change the model next to the message box, and press **See it** to read exactly what the next model gets
3. Ask that model: *Where is the ladder?*

The demo's models are small scripts that look things up in the notes and read them out. The notes, the search and the hand-over are the real thing. If the port is taken you get one line that says so. Add `--port 18338`.

> **Tried:** the demo, on a Mac (Python 3.9) and in a bare Linux container (Python 3.14), clicked through in Chromium and in WebKit, the engine Safari uses. **Not proven yet:** Ollama, LM Studio, llama.cpp and cloud models themselves, a real Obsidian on the same folder, a real phone, Windows.

## What it does

- **Brain vault.** Notes are Markdown files with `[[links]]`. Open the same folder in [Obsidian](https://obsidian.md) or any editor
- **Front door.** One page with your rules and what is going on right now. Every model reads it first
- **Eternal sessions.** Conversations are kept word for word, whichever model answered
- **Nothing gets lost.** Before a note changes, the version before it goes to the archive. Nothing is deleted
- **A 3D view.** Every star is a note, a conversation or an earlier version. Every strand is a link you wrote, a shared topic, or the next in time. Click a star to read it. `cortex3d.html?galaxy=full` shows the example galaxy, whatever is in your own vault
- **Any model.** Ollama, LM Studio, llama.cpp, vLLM, or anything with the same chat format. Agents that speak MCP can join too

| A memory and everything it is linked to | Another model takes over |
|---|---|
| ![One note in the 3D view with its links](docs/memory.jpg) | ![The next model gets your rules, matching notes and the whole conversation](docs/switch.jpg) |

| What the next model reads | What changed, and the way back |
|---|---|
| ![The exact text a model gets](docs/handoff.jpg) | ![Comparing an old version with today](docs/archive.jpg) |

<img src="docs/phone.jpg" width="280" alt="Spark Cortex on a phone-sized screen">

## Use it for real

```bash
python3 -m spark_cortex                        # your notes go to ~/.spark-os/cortex/vault
python3 -m spark_cortex --vault ~/Notes        # or use a folder you already have
```

Open **Setup** to add a model. It writes `~/.spark-os/cortex.yaml`: see [cortex.example.yaml](cortex.example.yaml).

**With your own Obsidian vault**, Spark Cortex adds `FRONT_DOOR.md`, `MEMORY.md` and an `_archive` folder. If you already have a page with one of those names, your text stays and ours goes below it. In Obsidian, add `_archive` under Settings, Files and links, Excluded files.

### Connect an agent (MCP)

Setup shows this with the right paths filled in. Paste it into your agent's MCP settings:

```json
{"mcpServers": {"spark-cortex": {"command": "python3", "args": ["-m", "spark_cortex", "mcp"], "env": {"PYTHONPATH": "/path/to/spark-cortex"}}}}
```

| Tool | |
|---|---|
| `front_door`, `search`, `card` | Read the rules, search the notes, open one |
| `recall`, `sessions`, `handoff` | Search old conversations, list them, carry one on |
| `save_note`, `change_note`, `retire_note` | Write. Every note says who wrote it |
| `log` | Add to the conversation, so the next model can read it |

Scripts can use the same tools with `POST /api/tool` or from the command line: `python3 -m spark_cortex search bed leveling`.

**On your phone or a wall screen:** start it with `--lan`. It prints an address with a key in it. That connection is not encrypted, so use it only on a network you trust.

## The rules it keeps

- **A change needs the version you read.** If somebody else changed the note since, you get an error instead of a lost edit.
- **Only you make rules.** Agents can't write, change or retire a note of the type `rule`, because every model obeys those. They can suggest one as an `idea`.
- **Edits in other editors count too.** Spark Cortex notices them the next time it looks and keeps the version before: one copy per ten minutes of typing.
- **The hand-over is not a summary.** The next model gets your rules, up to three matching notes and the newest messages, word for word, until three quarters of its memory is full. The page tells you how many older messages didn't fit. They stay searchable.

## Your files

```
~/.spark-os/cortex/
  vault/                  your notes, one Markdown file each
    FRONT_DOOR.md         what every model reads first (written for you)
    MEMORY.md             every note in one line (written for you)
    _archive/             earlier versions, and trail.jsonl: who did what, when
  sessions/main.jsonl     the conversation, one line of JSON per message
  *.db                    the search index. Delete it and it is built again
```

A note can be of the type rule, now, project, howto, reference, person, note, idea, or a word of your own.

## Privacy

- Nothing leaves your home unless you add a cloud model. Internet addresses are refused.
- **A cloud model is off by default.** You add it by hand in `cortex.yaml` with `cloud: true`. That company then gets your rules, matching notes and the conversation with every question. The page shows "Uses the cloud" all the time.
- **An MCP agent that runs in the cloud** sends what it reads here to its company. We can't see or stop that.
- Notes and conversations are not encrypted. Any program running under your name can read and change them.
- The page loads nothing from elsewhere: no fonts, scripts or statistics.

## What it can't do

- **It doesn't fetch old chats** from ChatGPT, Claude or any other service. It keeps what goes through it from now on.
- **An MCP agent has to choose to log.** We ask it to, but if it doesn't call `log`, that conversation isn't here. What you type on this page is always saved.
- **Search compares letters, not meaning.** It finds word endings, parts of words and small typos in longer words. "Car" doesn't find "vehicle".
- **It's for one person.** There are no accounts, and no sync between computers. Your own sync tool can copy the folder, but don't write on two computers at once.
- Pictures and PDFs in your vault are left alone and not searched.

## How far it is tested

| | State |
|---|---|
| Notes, archive, sessions, search, MCP, the page | 91 automatic tests, the page in a real browser engine (Chromium), desktop and phone size |
| Several programs writing at once | Tested with two programs and 20 writers |
| MCP | Tested with the official Python SDK as the client. **Not tried with a particular agent app yet** |
| Talking to models | Tested with pretend servers, and one short talk with a real 30B model on a home server: it answered from the notes and saved one |
| Ollama, LM Studio, llama.cpp themselves, and cloud models | **Not tried yet** |
| A real Obsidian on the same folder | **Not tried yet.** Its file format and its way of saving are tested |
| Linux | Every test of version 1 but the browser ones, in a Debian 12 container |
| Windows, Safari, a real phone | Not tried yet |

The 3D view of 2,400 notes takes about 4 seconds the first time and again after a change. With 5,000 notes on a Mac, the first look at the folder took 5 seconds, a search about a tenth of a second, and saving a change a third of a second.

```bash
python3 -m unittest                     # the browser tests need playwright with its Chromium, or they are skipped
python3 scripts/privacy_gate.py         # looks for personal things in every file and every commit
```

## Part of Spark OS

It works alone, and with the other [Spark OS Lab](https://sparkoslab.github.io) apps: `spark-os install cortex`.

| | |
|---|---|
| **Start here** | [Spark OS](https://github.com/sparkoslab/spark-os): one command and one page for everything below |
| **Home** | [Home](https://github.com/sparkoslab/spark-home) lights, plugs, climate · [Cams](https://github.com/sparkoslab/spark-security-cams) every camera on one page · [Eye](https://github.com/sparkoslab/sparks-eye) weather, earthquakes and aircraft on one map · [VPN](https://github.com/sparkoslab/spark-vpn) a private way into your home |
| **AI** | [Voice](https://github.com/sparkoslab/spark-voice) talk to your own model · [Cortex](https://github.com/sparkoslab/spark-cortex) one memory for every model · [Room](https://github.com/sparkoslab/spark-room) agents that settle objections before they act · [Switch](https://github.com/sparkoslab/spark-switch) one address for all your models |
| **Every day** | [Orders](https://github.com/sparkoslab/spark-orders) deliveries from your own mailbox · [GPS](https://github.com/sparkoslab/spark-gps) maps and directions that work offline · [Auto](https://github.com/sparkoslab/spark-auto) your car in 3D · [Stream](https://github.com/sparkoslab/spark-stream) your own films and music · [Remote](https://github.com/sparkoslab/spark-remote) your phone as a trackpad |
| **3D printing** | [Printer](https://github.com/sparkoslab/spark-printer) watch and steer a Bambu Lab printer · [Glow](https://github.com/sparkoslab/spark-gridfinity-glow) drawers that light up · [Labels](https://github.com/sparkoslab/spark-labels) two-color drawer labels · [AMS Stacker](https://github.com/sparkoslab/spark-ams-stacker) two AMS units over a P2S |
| **Build it** | [Glass Orb V1](https://github.com/sparkoslab/spark-orb-v1) a glass orb for your desk · [Dual Rack](https://github.com/sparkoslab/spark-dual-rack) a tower for two small AI computers |

Found it useful? A star helps other people find it. Something broken? [Open an issue](https://github.com/sparkoslab/spark-cortex/issues), and leave your keys and addresses out of it.

## License

**Free for personal use**: your home, your home lab, learning and hobby projects, under the [PolyForm Noncommercial License 1.0.0](LICENSE). **If you use it to make money, you need a paid license**: [what counts, and how to get one](COMMERCIAL_LICENSE.md).

Everything up to commit [`adcb57d`](https://github.com/sparkoslab/spark-cortex/tree/adcb57d) came out under MIT, and those copies stay MIT.

Not made by or connected with Obsidian, Ollama, LM Studio, OpenAI, Anthropic or the other makers named here.
