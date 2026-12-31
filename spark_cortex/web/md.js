'use strict';
// Markdown to HTML, the everyday part of it. Everything is escaped first, so a note can't put code into the page.
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const noteLink = (name, shown) => `<a class="wiki" href="#note/${encodeURIComponent(name.trim().replace(/\.md$/i, ''))}">${shown}</a>`;
function inline(s, titles) {
  const kept = [], keep = h => `\u0001${kept.push(h) - 1}\u0002`;
  s = s.replace(/[\u0001\u0002]/g, '').replace(/`([^`]+)`/g, (_, c) => keep(`<code>${esc(c)}</code>`))
    .replace(/!?\[\[([^\[\]|#]+)(#[^\[\]|]*)?(?:\\?\|([^\[\]]*))?\]\]/g, (_, n, h, t) => keep(noteLink(n, esc(t || titles && titles[n.trim().toLowerCase()] || n))))
    .replace(/\[([^\[\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, t, u) => keep(`<a href="${esc(u)}" target="_blank" rel="noreferrer">${esc(t)}</a>`))
    .replace(/https?:\/\/[^\s<>()\u0001]+[^\s<>().,;:!?\u0001]/g, u => keep(`<a href="${esc(u)}" target="_blank" rel="noreferrer">${esc(u)}</a>`));
  s = esc(s).replace(/(\*\*|__)(?=\S)(.+?)\1/g, '<b>$2</b>').replace(/(^|[^\w*])\*(?=[^\s*])([^*]+?)\*(?!\w)/g, '$1<i>$2</i>').replace(/(^|[^\w])_(?=[^\s_])([^_]+?)_(?!\w)/g, '$1<i>$2</i>').replace(/~~(.+?)~~/g, '<s>$1</s>');
  for (let i = 0; i < 3 && /\u0001/.test(s); i++) s = s.replace(/\u0001(\d+)\u0002/g, (_, i) => kept[i]);
  return s;
}
function markdown(text, titles) {
  const lines = String(text).replace(/\r\n?/g, '\n').split('\n'), out = [], go = s => inline(s, titles);
  let i = 0;
  const item = /^(\s*)([-*+]|\d+[.)])\s+(.*)$/, starts = l => !l.trim() || /^\s*(#{1,6}\s|```|~~~|>)/.test(l) || item.test(l) || /^\s*([-*_])(\s*\1){2,}\s*$/.test(l);
  const list = depth => {
    const first = lines[i].match(item), tag = /\d/.test(first[2]) ? 'ol' : 'ul'; let h = `<${tag}${tag === 'ol' && parseInt(first[2]) !== 1 ? ` start="${parseInt(first[2])}"` : ''}>`;
    while (i < lines.length) {
      const m = lines[i].match(item);
      if (!m || m[1].length < depth) break;
      if (m[1].length > depth + 1) { h = h.replace(/<\/li>$/, '') + list(m[1].length) + '</li>'; continue; }
      if (/\d/.test(m[2]) !== (tag === 'ol')) break;
      i++;
      let t = m[3];
      while (i < lines.length && lines[i].trim() && /^\s+/.test(lines[i]) && !item.test(lines[i])) t += ' ' + lines[i++].trim();
      const task = t.match(/^\[([ xX])\]\s+(.*)$/);
      h += task ? `<li class="task${task[1] === ' ' ? '' : ' done'}"><span class="box${task[1] === ' ' ? '' : ' on'}" role="img" aria-label="${task[1] === ' ' ? 'open' : 'done'}"></span>${go(task[2])}</li>` : `<li>${go(t)}</li>`;
      if (i + 1 < lines.length && !lines[i].trim() && item.test(lines[i + 1])) i++;
    }
    return h + `</${tag}>`;
  };
  while (i < lines.length) {
    const l = lines[i]; let m;
    if (!l.trim()) { i++; continue; }
    if ((m = l.match(/^\s*(```|~~~)/))) {
      const code = []; i++;
      while (i < lines.length && !lines[i].trim().startsWith(m[1])) code.push(lines[i++]);
      i++; out.push(`<pre><code>${esc(code.join('\n'))}</code></pre>`);
    } else if ((m = l.match(/^\s*(#{1,6})\s+(.*?)\s*#*\s*$/))) { i++; const n = Math.min(4, m[1].length + (m[1].length === 1 ? 1 : 0)); out.push(`<h${n}>${go(m[2])}</h${n}>`); }
    else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(l)) { i++; out.push('<hr>'); }
    else if (/^\s*>/.test(l)) { const q = []; while (i < lines.length && /^\s*>/.test(lines[i])) q.push(lines[i++].replace(/^\s*>\s?/, '')); out.push(`<blockquote>${go(q.join(' '))}</blockquote>`); }
    else if ((m = l.match(item))) out.push(list(m[1].length));
    else if (/\|/.test(l) && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(lines[i + 1] || '')) {
      const cells = r => r.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => go(c.trim()));
      let h = `<table><tr>${cells(l).map(c => `<th>${c}</th>`).join('')}</tr>`; i += 2;
      while (i < lines.length && /\|/.test(lines[i])) h += `<tr>${cells(lines[i++]).map(c => `<td>${c}</td>`).join('')}</tr>`;
      out.push(h + '</table>');
    } else { const p = [l]; i++; while (i < lines.length && !starts(lines[i])) p.push(lines[i++]); out.push(`<p>${p.map(go).join('<br>')}</p>`); }
  }
  return `<div class="md">${out.join('')}</div>`;
}
