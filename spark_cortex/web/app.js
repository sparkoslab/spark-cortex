'use strict';
const $ = (s, el = document) => el.querySelector(s);
const ICON = { gear: 'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6ZM12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1', x: 'M6 6l12 12M18 6 6 18', back: 'M15 5l-7 7 7 7' };
const icon = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[n]}"/></svg>`;
const KIND = { rule: 'Rules', now: 'Right now', project: 'Projects', howto: 'How to', reference: 'Facts to look up', person: 'People', note: 'Notes', idea: 'Ideas' };
const ONE = { rule: 'Rule', now: 'Right now', project: 'Project', howto: 'How to', reference: 'Fact', person: 'Person', note: 'Note', idea: 'Idea' };
const COLOR = ['#50d7ff', '#b79bff', '#7dffc0', '#ffb36b', '#ff9ccf', '#9fd0ff', '#e3f08a'];
const DID = { added: 'added', changed: 'changed', retired: 'retired', removed: 'deleted the file', renamed: 'renamed', restored: 'brought back' };

let S = null, notes = [], card = null, talk = null, trail = [], kept = null, found = null, door = '', edit = null, set = null, spots = null, ho = null, model = {}, at = {}, rev = '', bad = '';

// ---- talking to the server ----
async function ask(path, body) {
  const r = await fetch('api/' + path, body ? { method: 'POST', headers: { 'X-Spark': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {});
  const j = await r.json();
  if (!r.ok) throw new Error(j.error);
  return j;
}
let hush;
function toast(t) { const el = $('#toast'); el.textContent = t[0].toUpperCase() + t.slice(1); el.classList.add('on'); clearTimeout(hush); hush = setTimeout(() => el.classList.remove('on'), 6000); }
const say = e => toast(e instanceof TypeError ? "Can't reach Spark Cortex on your computer" : e.message || 'Something went wrong');
const tried = fn => async (...a) => { try { return await fn(...a); } catch (e) { say(e); } };
const u = encodeURIComponent;
const go = (...p) => { const h = '#' + p.map(u).join('/'); if (location.hash === h) route(); else location.hash = h; };

// ---- where we are: the address after the # ----
function here() { const [tab, a = '', b = ''] = location.hash.slice(1).split('/').map(decodeURIComponent); return { tab: ['note', 'talk', 'archive', 'setup'].includes(tab) ? tab : 'note', a, b, bare: !a }; }
const phone = () => matchMedia('(max-width: 760px)').matches;
const route = tried(async () => {
  const w = here(), moved = w.tab !== at.tab || w.a !== at.a || w.b !== at.b;
  at = w; bad = '';
  if (moved) { edit = null; ho = null; if (w.tab !== 'talk') talk = null; if (w.tab !== 'setup') set = null; }
  await load(moved);
});
async function load(moved) {
  const w = at, still = () => at === w;
  try {
    if (w.tab === 'note') {
      const [n, d, c] = await Promise.all([ask('notes'), w.a === '' ? ask('front_door') : 0, w.a ? ask('card?name=' + u(w.a)) : null]);
      if (!still()) return;
      notes = n.notes; if (d) door = d.text; if (!edit) card = c;
    } else if (w.tab === 'talk') {
      const id = w.a || 'main', t = await ask(`session?id=${u(id)}${w.b ? '&at=' + u(w.b) : ''}`);
      if (!still()) return;
      talk = t;
    } else if (w.tab === 'archive') {
      const [t, k] = await Promise.all([ask('archive'), w.a ? ask('kept?name=' + u(w.a)) : null]);
      if (!still()) return;
      trail = t.trail; kept = k;
    } else if (!set) { set = await ask('setup'); look(''); }
  } catch (e) { if (!still()) return; if (e instanceof TypeError) throw e; bad = e.message; card = kept = null; }
  if (moved && at.tab === 'talk') at.fresh = true;
  draw();
  if (at.tab === 'talk') await preview();
}

// ---- small pieces ----
const day = iso => { const d = new Date(iso); if (isNaN(d)) return ''; const s = (Date.now() - d) / 1000; return s < 60 ? 'just now' : s < 3600 ? Math.floor(s / 60) + ' min ago' : d.toDateString() === new Date().toDateString() ? d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }) : d.toLocaleDateString([], { month: 'short', day: 'numeric', ...(d.getFullYear() !== new Date().getFullYear() ? { year: 'numeric' } : {}) }); };
const names = () => [...new Set([...S.models.map(m => m.name), ...S.sessions.flatMap(s => s.models)])];
const color = n => n === 'You' ? '#f3f8fb' : COLOR[Math.max(0, names().indexOf(n)) % COLOR.length];
const mark = s => esc(s.replace(/\[\[|\]\]/g, '')).replace(/\u0002/g, '<mark>').replace(/\u0003/g, '</mark>');
const did = t => `${esc(t.by)} ${DID[t.did] || esc(t.did)}${t.did === 'removed' ? '' : ' it'}, ${day(t.at)}${t.why ? '. ' + esc(t.why) : ''}`;
const many = (n, w) => `${n.toLocaleString()} ${w}${n === 1 ? '' : 's'}`;
const plain = s => s.replace(/!?\[\[([^\[\]|#]+)[^\[\]]*\]\]/g, (_, n) => n.replace(/-/g, ' ')).replace(/[*`]/g, '');
function put(el, html) { if (el.html !== html) { el.html = html; el.innerHTML = html; return true; } }
const titles = () => Object.fromEntries(notes.map(n => [n.key.toLowerCase(), n.title]));
const back = `<button class="round back" data-back aria-label="Back to the list">${icon('back')}</button>`;
const item = (href, title, text, on, cls = '') => `<a class="it ${cls}" href="${href}" aria-current="${!!on}"><b>${title}</b>${text ? `<small>${text}</small>` : ''}</a>`;

// ---- drawing ----
function draw() {
  if (!S) return;
  const cloud = S.models.filter(m => m.cloud), w = $('#where');
  w.hidden = false; w.className = 'pill' + (cloud.length ? ' warn' : ''); w.textContent = S.demo ? 'Demo' : cloud.length ? 'Uses the cloud: ' + cloud.map(m => m.name).join(', ') : 'Stays at home';
  document.querySelectorAll('#tabs button').forEach(b => b.setAttribute('aria-selected', b.dataset.tab === at.tab));
  const setup = at.tab === 'setup';
  $('#set').hidden = !setup; $('#side').hidden = $('#page').hidden = setup;
  $('#main').className = at.a || edit ? 'one' : '';
  if (setup) return drawSetup();
  drawList();
  ({ note: drawNote, talk: drawTalk, archive: drawKept })[at.tab]();
}
function drawList() {
  let h = '';
  if (found) {
    const n = found.notes.map(x => item('#note/' + u(x.key), esc(x.title), (x.near ? `close to “${esc(x.near)}”: ` : '') + mark(x.bit || x.description), at.a === x.key && at.tab === 'note', x.replaced_by ? 'old' : ''));
    const s = found.said.map(x => item(`#talk/${u(x.session)}/${x.n}`, `${esc(x.by)}, ${day(x.at)}`, mark(x.bit), at.tab === 'talk' && at.a === x.session && +at.b === x.n));
    const o = found.old.map(x => item('#archive/' + u(x.key), esc(x.title), mark(x.bit || x.description), at.tab === 'archive' && at.a === x.key));
    h = (n.length ? '<p class="h">Notes</p>' + n.join('') : '') + (s.length ? '<p class="h">Said in conversations</p>' + s.join('') : '') + (o.length ? '<p class="h">In the archive</p>' + o.join('') : '') || '<p class="empty">Nothing matches. It looks for words, not meaning, so try another word.</p>';
  } else if (at.tab === 'note') {
    const kinds = [...new Set(notes.map(n => n.type))].sort((a, b) => { const k = Object.keys(KIND), i = x => (k.indexOf(x) + 1 || 99); return i(a) - i(b) || (a < b ? -1 : 1); });
    h = '<button data-new>New note</button>' + item('#note', 'Front door', 'What every model reads first', !at.a, 'door') + kinds.map(k => `<p class="h">${esc(KIND[k] || k)}</p>` + notes.filter(n => n.type === k).map(n => item('#note/' + u(n.key), esc(n.title), n.replaced_by ? 'Replaced by a newer note' : esc(plain(n.description)), card && at.a && card.key === n.key, n.replaced_by ? 'old' : '')).join('')).join('');
  } else if (at.tab === 'talk') {
    h = '<button data-session>New conversation</button>' + S.sessions.map(s => item('#talk/' + u(s.id), esc(s.title), `${many(s.turns, 'message')}${s.models.length ? ' with ' + esc(s.models.join(', ')) : ''}${s.last ? ' · ' + day(s.last) : ''}`, (at.a || 'main') === s.id)).join('');
  } else h = trail.map(t => t.kept ? item('#archive/' + u(t.kept), esc(t.note), did(t), at.a === t.kept) : `<div class="it"><b>${esc(t.note)}</b><small>${did(t)}</small></div>`).join('') || '<p class="empty">Nothing here yet. Every version that gets replaced ends up here.</p>';
  put($('#list'), h);
}
function sheet(head, body, foot = '') { put($('#head'), back + head); const b = put($('#body'), body); put($('#foot'), foot); return b; }

function drawNote() {
  if (bad) return sheet('<div class="grow"><h2>Not there</h2></div>', `<div class="empty"><p>${esc(bad)}.</p><button data-new="${esc(at.a)}">Write it</button></div>`);
  if (!at.a) return sheet('<div class="grow"><h2>Front door</h2><p>Every model reads this first, whichever one it is. It is written from your notes.</p></div>', markdown(door.replace(/^# .*\n/, '').replace('[[MEMORY]]', 'MEMORY.md'), titles()));
  const c = card;
  if (!c) return;
  if (edit) {
    if ($('#raw')) return;
    return sheet(`<div class="grow"><h2>${esc(c.title)}</h2><p>The version before this one goes to the archive.</p></div><button data-leave>Cancel</button><button class="primary" data-write>Save</button>`, `<textarea id="raw" aria-label="The whole note" spellcheck="false">${esc(edit.raw)}</textarea>`);
  }
  const versions = c.history.filter(h => h.kept);
  if (sheet(`<div class="grow"><h2>${esc(c.title)}</h2><p>${c.by ? esc(c.by) + ', ' : ''}${day(c.updated)}</p></div><button data-edit>Edit</button><button data-retire>Retire</button>`,
    `<div class="pills"><span class="pill ${c.type === 'rule' ? 'live' : ''}">${esc(ONE[c.type] || c.type)}</span>${c.tags.map(t => `<span class="pill plain">${esc(t)}</span>`).join('')}</div>${c.replaced_by ? `<p class="note">A newer note takes the place of this one: ${noteLink(c.replaced_by, esc(titles()[c.replaced_by.toLowerCase()] || c.replaced_by))}</p>` : ''}${markdown(c.body.replace(/^\s*# .*\n?/, ''), titles())}
<div class="around">${c.linked_from.length ? `<p class="h">Linked from</p><div class="links">${c.linked_from.map(k => `<a class="chip" href="#note/${u(k)}">${esc(c.titles[k])}</a>`).join('')}</div>` : ''}${c.links.some(l => !l.key) ? `<p class="h">Links to notes nobody wrote yet</p><div class="links">${c.links.filter(l => !l.key).map(l => `<button class="chip missing" data-new="${esc(l.name)}">${esc(l.name)}</button>`).join('')}</div>` : ''}
<p class="h">Earlier versions</p>${versions.length ? versions.map(h => `<div class="ev"><span>${did(h)}</span><a class="chip" href="#archive/${u(h.kept)}">See what changed</a></div>`).join('') : '<p class="dim">None. This is the first one.</p>'}</div>`)) $('#body').scrollTop = 0;
}

function message(t) {
  if (t.who === 'switch') return `<div class="switch" data-n="${t.n}">${esc(t.text)}</div>`;
  return `<article class="m${+at.b === t.n ? ' hit' : ''}" data-n="${t.n}" data-who="${t.who}" style="--c:${color(t.by)}"><span class="face" aria-hidden="true">${esc((t.by || '?')[0].toUpperCase())}</span><div><div class="who"><b>${esc(t.by)}</b>${day(t.at)}</div>${markdown(t.text, titles())}${t.used.length ? `<div class="links"><small>Notes it had</small>${t.used.map(k => `<a class="chip" href="#note/${u(k)}">${esc(titles()[k.toLowerCase()] || k)}</a>`).join('')}</div>` : ''}</div></article>`;
}
const lastModel = () => { const t = talk.turns.filter(t => t.who !== 'you').pop(); return t && t.by; };
const chosen = () => { const l = talk && lastModel(), has = n => S.models.some(m => m.name === n); return has(model[talk.id]) ? model[talk.id] : has(l) ? l : (S.models[0] || {}).name || ''; };
function drawTalk() {
  if (bad || !talk) return sheet('<div class="grow"><h2>Not there</h2></div>', `<div class="empty"><p>${esc(bad)}.</p></div>`);
  const s = S.sessions.find(s => s.id === talk.id) || { title: talk.id, turns: 0 }, busy = S.busy[talk.id], stuck = S.trouble[talk.id], box = $('#body'), low = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
  if (!notes.length) ask('notes').then(n => { notes = n.notes; draw(); }).catch(() => { });
  const pick = chosen(), had = lastModel(), swap = had && pick && had !== pick;
  const wrote = put($('#head'), back + `<div class="grow"><h2>${esc(s.title)}</h2><p>${many(s.turns, 'message')}, kept on this computer</p></div>${talk.turns.length ? '<button data-read>What the model reads</button>' : ''}`) | put(box, talk.turns.length || busy ? (talk.more ? '<button id="more" data-more>Earlier messages</button>' : '') + talk.turns.map(message).join('') + (busy ? `<p class="think">${esc(busy)} is reading the notes</p>` : '') + (stuck && !busy ? `<div class="note row"><span class="grow">${esc(stuck)}</span><button data-again>Try again</button></div>` : '')
    : `<div class="empty"><h2>One conversation, any model</h2><p>What you say here is kept as a plain text file on your computer. Change the model whenever you like: the next one gets your rules, your notes and this conversation.</p></div>`);
  const text = $('#text') ? $('#text').value : '', focus = document.activeElement === $('#text');
  const big = ho && ho.for === talk.id + ' ' + pick ? ho : null;
  const grew = put($('#foot'), S.models.length ? (swap ? `<div id="take"><span class="grow"><b>${esc(pick)} takes over from ${esc(had)}</b><span>${big ? `It gets your rules, ${many(big.notes.length, 'matching note')} and ${big.left_out ? `the latest ${big.count} of ${big.count + big.left_out} messages` : big.count === 1 ? 'the message' : `all ${big.count} messages`}. ${big.left_out ? 'The rest stays searchable.' : 'Nothing is lost.'}` : 'Looking at what it gets to read'}</span></span><button data-read>See it</button></div>` : '')
    + `<form id="write"><select id="model" aria-label="Model">${S.models.map(m => `<option ${m.name === pick ? 'selected' : ''} value="${esc(m.name)}">${esc(m.name)}${m.cloud ? ' (cloud)' : ''}</option>`).join('')}</select><input id="text" autocomplete="off" aria-label="Your message" placeholder="${S.demo ? 'How do I level the bed?' : 'Your message'}"><button class="primary" ${busy ? 'disabled' : ''}>Send</button></form>` : '<div class="empty" style="margin:0 auto"><p>To talk here, add a model. Agents that use the MCP server can already read and write this conversation.</p><button class="primary" data-tab="setup">Set up</button></div>');
  if (grew && $('#text')) { $('#text').value = text; if (focus) $('#text').focus(); }
  if (at.fresh || (wrote || grew) && low) { at.fresh = false; const hit = at.b && $(`#body [data-n="${+at.b}"]`); if (hit) hit.scrollIntoView({ block: 'center' }); else box.scrollTop = box.scrollHeight; }
}
async function preview() {                                   // what the chosen model would read, for the banner and the dialog
  if (!talk || !S.models.length) return;
  const pick = chosen(), key = talk.id + ' ' + pick;
  const p = await ask(`handoff?session=${u(talk.id)}&model=${u(pick)}`), total = (S.sessions.find(s => s.id === p.session) || {}).turns || 0;
  if (talk && key === talk.id + ' ' + chosen()) { ho = { ...p, for: key, model: pick, count: total - p.left_out }; draw(); }
}
function readDialog() {
  if (!ho) return;
  const box = $('#box'), C = ['#8fa7b5', '#50d7ff', '#b79bff', '#7dffc0'];
  const c = p => C[p.name.startsWith('Intro') ? 0 : p.name.startsWith('Front') ? 1 : p.name.startsWith('Match') ? 2 : 3];
  box.className = 'glass float wide';
  box.innerHTML = `<form method="dialog"><div class="row"><h2 class="grow">What ${esc(ho.model)} gets to read</h2><button class="round" aria-label="Close">${icon('x')}</button></div>
<p class="dim">Exactly this text and your new message, no summary. About ${ho.tokens.toLocaleString()} of its ${ho.size.toLocaleString()} tokens; a quarter stays free for the answer.${ho.left_out ? ` ${many(ho.left_out, 'older message')} didn't fit. They stay in the file, and the model can search them.` : ''}${ho.too_big ? ' <b>That is more than it can hold.</b> Pick a model with more room, or shorten your rules.' : ''}</p>
<div class="meter" aria-hidden="true">${ho.parts.map(p => `<i style="--c:${c(p)};width:${p.tokens / ho.size * 100}%"></i>`).join('')}</div>
${ho.parts.map(p => `<details class="part"><summary><span style="color:${c(p)}">●</span>${esc(p.name)}<small>${p.tokens.toLocaleString()} tokens</small></summary><pre>${esc(p.text)}</pre></details>`).join('')}</form>`;
  box.onclose = null; box.showModal();
}

// ---- the archive ----
function diff(a, b) {                                        // line by line: what is only in the old one, only in the new one, or in both
  a = a.split('\n'); b = b.split('\n');
  let s = 0, e = 0; const out = [];
  while (s < a.length && s < b.length && a[s] === b[s]) s++;
  while (e < a.length - s && e < b.length - s && a[a.length - 1 - e] === b[b.length - 1 - e]) e++;
  const x = a.slice(s, a.length - e), y = b.slice(s, b.length - e);
  a.slice(0, s).forEach(l => out.push(['', l]));
  if (x.length * y.length > 4e6) { x.forEach(l => out.push(['del', l])); y.forEach(l => out.push(['add', l])); }      // comparing 2,000 by 2,000 lines takes a moment, more would freeze the page
  else {
    const L = Array.from({ length: x.length + 1 }, () => new Uint32Array(y.length + 1));
    for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) L[i][j] = x[i] === y[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
    for (let i = 0, j = 0; i < x.length || j < y.length;) if (i < x.length && j < y.length && x[i] === y[j]) { out.push(['', x[i++]]); j++; } else if (j >= y.length || i < x.length && L[i + 1][j] >= L[i][j + 1]) out.push(['del', x[i++]]); else out.push(['add', y[j++]]);
  }
  if (e) a.slice(a.length - e).forEach(l => out.push(['', l]));
  return out;
}
function drawKept() {
  if (bad) return sheet('<div class="grow"><h2>Not there</h2></div>', `<div class="empty"><p>${esc(bad)}.</p></div>`);
  if (!kept) return sheet('<div class="grow"><h2>Archive</h2><p>Nothing is written over and nothing is deleted.</p></div>', `<div class="empty"><h2>${many(trail.filter(t => t.kept).length, 'earlier version')}</h2><p>When a note changes, the version before it goes here, whether you, a model or another editor changed it. Pick one to compare it or bring it back.</p></div>`);
  const k = kept, page = k.note === 'FRONT_DOOR' || k.note === 'MEMORY';
  if (sheet(`<div class="grow"><h2>${esc(k.title)}</h2><p>${k.did ? did(k) : 'An old copy'}</p></div>${page ? '' : '<button class="primary" data-restore>Bring this back</button>'}`,
    k.today === null ? `<div class="pills"><span class="pill warn">Not in the vault any more</span></div><pre class="diff">${esc(k.raw)}</pre>` : `<div class="pills"><span class="pill bad">Only in this old copy</span><span class="pill ok">Only in the note today</span></div><pre class="diff">${diff(k.raw, k.today).map(([c, l]) => `<div class="${c}">${esc(l)}</div>`).join('')}</pre>`)) $('#body').scrollTop = 0;
}

// ---- setup ----
const look = tried(async url => { if (!url) spots = null; const got = (await ask('find', { url })).found; spots = [...(spots || []).filter(f => !got.some(g => g.url === f.url)), ...got]; if (set) drawSetup(); });
function drawSetup() {
  if (!set) return;
  const list = (spots || []).flatMap(f => f.models.map(m => ({ v: f.url + ' ' + m, t: `${m} (${f.name})` })));
  const pick = m => { const v = m.url + ' ' + m.model, all = !m.url || list.some(o => o.v === v) ? list : [{ v, t: m.model }, ...list]; return `<select data-f="model"><option value="">Pick a model</option>${all.map(o => `<option value="${esc(o.v)}" ${o.v === v ? 'selected' : ''}>${esc(o.t)}</option>`).join('')}</select>`; };
  const el = document.activeElement, row = el && el.closest('.agent'), spot = !el || !$('#set').contains(el) ? '' : el.id ? '#' + el.id : row && el.dataset.f ? `.agent[data-i="${row.dataset.i}"] [data-f=${el.dataset.f}]` : '';
  const url = $('#url') ? $('#url').value : '', caret = spot && el.selectionStart;
  if (put($('#set'), `<div class="cards">
<div class="glass"><div class="row"><h2 class="grow">Models</h2><span class="pill ${list.length ? 'ok' : ''}">${spots === null ? 'Looking for models' : list.length ? many(list.length, 'model') + ' found' : 'No model found'}</span></div>
<p>They all share the same notes and conversations. Remove one and nothing it wrote is lost.</p>
${set.models.map((m, i) => m.cloud ? `<div class="agent" data-i="${i}"><div class="row"><b class="grow">${esc(m.name)}</b><span class="pill warn">Cloud</span><button data-less="${i}">Remove</button></div><small>Sends your rules, matching notes and the conversation to ${esc(m.url)}. Set in cortex.yaml.</small></div>` : `<div class="agent" data-i="${i}"><div class="two"><label>Name<input data-f="name" value="${esc(m.name)}"></label><label>Model${S.demo ? '<select disabled><option>a pretend one</option></select>' : pick(m)}</label></div><div class="two"><label>How much it can hold (tokens)<input data-f="context_tokens" type="number" min="1024" value="${esc(m.context_tokens)}"></label><div class="row" style="align-self:end;justify-content:flex-end"><button data-less="${i}">Remove</button></div></div></div>`).join('')}
<div class="row"><button data-more-models>Add a model</button></div>
<label>Models on another computer at home<span class="row"><input id="url" placeholder="http://192.168.1.50:11434"><button data-look>Look</button></span></label>
${spots && !list.length ? '<p>Nothing answers on this computer. <a href="https://ollama.com" target="_blank" rel="noreferrer">Ollama</a> is the easiest way to run a model: install it, get a model, then look again.</p><button data-look-here>Look again</button>' : ''}</div>
<div class="glass"><h2>Your notes</h2><p>A folder of plain Markdown files. Open the same folder in Obsidian, or point this at a vault you already have: it adds FRONT_DOOR.md, MEMORY.md and an _archive folder, and leaves the rest alone.</p>
<label>Folder<input id="vault" value="${esc(set.vault)}" placeholder="${esc(set.folder)}"></label></div>
<div class="glass"><h2>Connect your agents</h2><p>Any agent that speaks MCP can share this memory. Paste this into its settings. Note: an agent that runs in the cloud sends what it reads here to its company.</p>
<pre>${esc(JSON.stringify(set.mcp, null, 2))}</pre><div class="row"><button data-copy>Copy</button></div></div>
</div><div class="savebar">${S.demo ? '<button class="primary" disabled>The demo saves nothing</button>' : '<button class="primary" data-save>Save</button>'}</div>`)) {
    $('#url').value = url;                                   // news from the search must not wipe what you are typing
    if (spot && $(spot)) { $(spot).focus(); if (typeof caret === 'number') $(spot).setSelectionRange(caret, caret); }
  }
}

// ---- what you press ----
function form(title, inner, button, done, wide) {
  const box = $('#box');
  box.className = 'glass float' + (wide ? ' wide' : '');
  box.innerHTML = `<form><h2>${title}</h2>${inner}<div class="row end"><button type="button" data-shut>Cancel</button><button class="primary">${button}</button></div></form>`;
  $('form', box).onsubmit = tried(async e => { e.preventDefault(); await done(name => $(`[name=${name}]`, box).value); box.close(); });       // an error leaves the box open with everything you typed
  box.showModal();
}
const newNote = title => form('New note', `<label>Title<input name="title" required value="${esc(title || '')}"></label><label>Kind<select name="type">${Object.keys(ONE).map(k => `<option value="${k}" ${k === 'note' ? 'selected' : ''}>${ONE[k]}</option>`).join('')}</select></label><label>Text<textarea name="text"></textarea></label>`, 'Save', async v => go('note', (await ask('add', { title: v('title'), type: v('type'), text: v('text') })).key), true);
addEventListener('click', tried(async e => {
  const b = e.target.closest('button'), d = b && b.dataset;
  if (!b) return;
  if (b.id === 'gear') return at.tab === 'setup' ? go('note') : go('setup');
  if ('tab' in d) { found = null; $('#q').value = ''; return go(d.tab); }
  if ('back' in d) return edit ? (edit = null, load()) : go(at.tab);
  if ('shut' in d) return $('#box').close();
  if ('new' in d) return newNote(d.new);
  if ('session' in d) return form('New conversation', '<label>What is it about?<input name="title" required></label>', 'Start', async v => go('talk', (await ask('create', { title: v('title') })).id));
  if ('edit' in d) { edit = { raw: card.raw, version: card.version, name: card.key }; draw(); return $('#raw').focus(); }
  if ('leave' in d) { edit = null; return load(); }
  if ('write' in d) { await ask('write', { name: edit.name, raw: $('#raw').value, version: edit.version }); edit = null; toast('Saved. The version before is in the archive'); return load(); }
  if ('retire' in d) return form(`Retire “${esc(card.title)}”?`, '<p class="dim">It moves to the archive and models stop reading it. You can bring it back.</p><label>Why (optional)<input name="why"></label>', 'Retire', async v => { await ask('retire', { name: card.key, why: v('why'), version: card.version }); go('note'); });
  if ('restore' in d) { const { key } = await ask('restore', { kept: at.a }); toast('It is back in the vault'); return go('note', key); }
  if ('read' in d) { if (!ho) await preview(); return readDialog(); }
  if ('more' in d) { const h = $('#body').scrollHeight, t = await ask(`session?id=${u(talk.id)}&before=${talk.turns[0].n}`); talk = { ...talk, turns: [...t.turns, ...talk.turns], more: t.more }; draw(); $('#body').scrollTop = $('#body').scrollHeight - h; return; }
  if ('again' in d) { await ask('again', { session: talk.id, model: chosen() }); return poll(); }
  if ('copy' in d) { try { await navigator.clipboard.writeText(JSON.stringify(set.mcp, null, 2)); toast('Copied'); } catch { toast('Your browser blocks copying here. Select the text instead'); } return; }
  if (!set) return;
  if ('save' in d) { await ask('save', { vault: $('#vault').value, models: set.models }); set = null; toast('Saved'); await poll(); return go('note'); }
  if ('less' in d) set.models.splice(+d.less, 1);
  if ('moreModels' in d) { const f = (spots || [])[0], n = f ? f.models[0] : ''; let name = n || 'Model'; for (let i = 2; set.models.some(m => m.name === name); i++) name = `${n || 'Model'} ${i}`; set.models.push({ name, url: f ? f.url : '', model: n, context_tokens: set.context }); }
  if ('look' in d) return look($('#url').value.trim());
  if ('lookHere' in d) return look('');
  drawSetup();
}));
addEventListener('input', e => {
  const t = e.target;
  if (t.id === 'q') return search();
  if (t.id === 'raw' && edit) edit.raw = t.value;
  if (t.id === 'model' && talk) { model[talk.id] = t.value; draw(); return tried(preview)(); }
  if (!set) return;
  if (t.id === 'vault') { set.vault = t.value; return; }
  const row = t.closest('.agent'), f = t.dataset.f;
  if (!row || !f) return;
  const m = set.models[+row.dataset.i];
  if (f === 'model') { const i = t.value.indexOf(' '); m.url = t.value.slice(0, Math.max(0, i)); m.model = t.value.slice(i + 1); } else m[f] = f === 'context_tokens' ? +t.value || null : t.value;
});
addEventListener('submit', tried(async e => {
  if (e.target.id !== 'write') return;
  e.preventDefault();
  const el = $('#text'), text = el.value;
  if (!text.trim()) return;
  el.value = '';
  try { if (at.b) go('talk', talk.id); await ask('say', { session: talk.id, text, model: chosen() }); $('#body').scrollTop = $('#body').scrollHeight; await poll(); } catch (err) { if ($('#text')) $('#text').value = text; throw err; }
}));
let typing;
function search() { clearTimeout(typing); typing = setTimeout(tried(async () => { const q = $('#q').value.trim(), got = q ? await ask('search?q=' + u(q)) : null; if (q === $('#q').value.trim()) { found = got; draw(); } }), 120); }

// ---- staying up to date ----
let next, polling = false;
async function poll() {
  clearTimeout(next);
  if (polling) { next = setTimeout(poll, 100); return; }
  polling = true;
  try {
    const s = await ask('state'), had = S && JSON.stringify([S.busy, S.trouble]);
    $('#lost').hidden = true; S = s;
    $('#sum').textContent = many(s.sessions.reduce((n, x) => n + x.turns, 0), 'message') + ' in ' + many(s.sessions.length, 'conversation');
    if (rev !== s.rev) { rev = s.rev; if (at.tab) { if (found) search(); if (!at.b || at.tab !== 'talk') await load(); } } else if (had !== JSON.stringify([s.busy, s.trouble])) draw();
  } catch (e) { if (e instanceof TypeError) $('#lost').hidden = false; else say(e); }
  polling = false;
  next = setTimeout(poll, S && Object.keys(S.busy).length ? 500 : 2500);
}
addEventListener('hashchange', route);
$('#gear').innerHTML = icon('gear');
poll().then(route);
