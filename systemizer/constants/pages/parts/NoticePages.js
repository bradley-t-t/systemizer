/* The Alerts and Approvals pages: each item that waits, with its answers, and the ones answered lately. */
const only = { alerts: '', approvals: '' }, drafts = new Map(), sheets = new Map();  // only: the one system a page is narrowed to.
const cardOf = slug => cards.find(c => c.dataset.open === slug), nameOf = slug => { const c = cardOf(slug); return c ? c.dataset.name : String(slug || ''); };
// An item belongs to the system it is about and to the one that raised it, which is `by` when that is another.
const ownersOf = d => [...new Set([d.v.system, d.v.by].filter(Boolean))];
const fact = (label, text) => { if (!text) return []; const box = say('div', 'nt-f'); box.append(say('h3', '', label), say('p', '', String(text))); return [box]; };
function source(d) {
  const p = say('p', 'nt-s'), c = cardOf(d.v.system), day = dayOf(d.v.asked);
  if (c) { const a = say('a', '', c.dataset.name); a.href = '#' + d.v.system; a.dataset.open = d.v.system; p.append(a); } else if (d.v.system) p.append(say('span', '', String(d.v.system)));
  if (d.v.by && d.v.by !== d.v.system) p.append(say('span', '', 'Raised by ' + nameOf(d.v.by)));
  if (day) p.append(say('span', '', 'Asked ' + day));
  if (/^https:\/\//.test(d.v.url || '')) { const a = say('a', '', 'More on This'); a.href = d.v.url; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.append(icon('external-link')); p.append(a); }
  return p;
}
// One item that waits. Its buttons stay off while an answer is on its way, and what the reader typed outlives a redraw.
function sheet(page, d) {
  const v = d.v, box = say('article', 'nt'), key = page + '/' + d.id, note = say('p', 'nt-w'), words = say('textarea'), label = say('label', 'sr', 'Your Own Words on ' + titleOf(d)), row = say('div', 'nt-a');
  note.setAttribute('role', 'status'); words.id = label.htmlFor = 'words-' + page + '-' + d.id; words.rows = 2; words.maxLength = 1000; words.value = drafts.get(key) || '';
  const send = async answer => {
    const controls = all('button, textarea', box); controls.forEach(b => { b.disabled = true; }); note.textContent = 'Saving your answer.';
    try { await (await noticeStore).answer(page, d, answer, words.value.trim()); drafts.delete(key); }
    catch (e) { controls.forEach(b => { b.disabled = false; }); sync(); note.textContent = 'Your answer was not saved. ' + (e && /^[A-Z].*\.$/.test(e.message) ? e.message : 'Try again.'); }
  };
  let sync = () => {};
  words.addEventListener('input', () => { drafts.set(key, words.value); sync(); });
  const told = say('div', 'nt-q'), reply = say('div', 'nt-r'), head = say('header'), facts = say('div', 'nt-g');
  head.append(say('h2', '', titleOf(d)), source(d)); told.append(head, facts); box.append(told, reply);
  if (page === 'alerts') {
    facts.append(...fact('What Goes Wrong', v.harm), ...fact('What It Needs From You', v.needs));
    const picks = say('ul', 'nt-p'), given = (Array.isArray(v.choices) ? v.choices : []).filter(c => c && c.label);
    [...given, { label: NOTHING, does: 'It is left as it is.' }].forEach((c, i) => {
      const li = say('li'), b = button('nt-b', ''), head = say('b', '', String(c.label)); if (!i && given.length > 1) head.append(say('span', 'tag', 'Recommended'));
      b.append(head, say('span', '', String(c.does || '')), icon('send')); b.addEventListener('click', () => send(String(c.label))); li.append(b); picks.append(li);
    });
    words.placeholder = 'Or answer in your own words';
    const own = button('btn', 'Send', 'send'); own.addEventListener('click', () => send(OWN_WORDS)); sync = () => { own.disabled = !words.value.trim(); };
    row.append(note, own); reply.append(picks, label, words, row);
    if (Array.isArray(v.tried) && v.tried.length) {
      const more = say('details', 'nt-t'), ul = say('ul'); const open = say('summary', '', 'What Was Tried'); open.prepend(icon('chevron-right')); more.append(open, ul);
      v.tried.forEach(t => { const li = say('li'); li.append(say('b', '', String(t.route || '')), say('p', '', String(t.tried || '')), say('p', 'quiet', String(t.got || ''))); ul.append(li); }); told.append(more);
    }
  } else {
    facts.append(...fact('What Happens if You Approve', v.does), ...fact('Who It Would Contact, and How', v.contacts), ...fact('Why', v.why));
    words.placeholder = 'Add a condition or a reason (optional)';
    const yes = button('btn main', 'Approve', 'check'), no = button('btn', 'Decline', 'x'); yes.addEventListener('click', () => send('approved')); no.addEventListener('click', () => send('declined'));
    row.append(note, no, yes); reply.append(label, words, row);
  }
  sync(); return box;
}
function past(page, d) {
  const v = d.v, li = say('li'), text = say('div'), answer = page === 'alerts' ? v.answer : v.decision === 'approved' ? 'Approved' : 'Declined';
  text.append(say('b', '', titleOf(d)), source(d)); if (v.words) text.append(say('p', 'quiet', 'Your words: ' + v.words));
  const state = say('div', 'nt-d'); state.append(say('b', '', String(answer)), say('span', '', v.carried ? 'Acted on ' + dayOf(v.carried) : 'Waiting for its agent')); li.append(text, state); return li;
}
function drawNotices(page) {
  const list = $('list-' + page), mine = d => !only[page] || ownersOf(d).includes(only[page]), open = waiting(page), shownNow = open.filter(mine), parts = [];
  if (only[page]) { const row = say('div', 'nt-o'), b = button('btn', 'Show All'); b.addEventListener('click', () => { only[page] = ''; drawNotices(page); }); row.append(say('p', '', 'Only ' + nameOf(only[page])), b); parts.push(row); }
  if (!shownNow.length) parts.push(blank(page === 'alerts' ? 'bell' : 'circle-check', page === 'alerts' ? 'Nothing needs you.' : 'Nothing waits for your approval.'));
  // An item that has not changed keeps the sheet it has, so a reader who is typing is left alone.
  shownNow.forEach(d => { const key = page + '/' + d.id, says = JSON.stringify(d.v); let kept = sheets.get(key); if (!kept || kept.says !== says) { kept = { says, box: sheet(page, d) }; sheets.set(key, kept); } parts.push(kept.box); });
  const live = new Set(open.map(d => page + '/' + d.id)); [...sheets.keys()].forEach(k => { if (k.startsWith(page + '/') && !live.has(k)) sheets.delete(k); });
  const when = d => String(d.v.answered || d.v.decided || ''), done = notices[page].filter(d => isAnswered(page, d.v) && mine(d)).sort((a, b) => when(b).localeCompare(when(a))).slice(0, 20);
  if (done.length) { const ul = say('ul', 'nt-l'); ul.append(...done.map(d => past(page, d))); parts.push(say('h2', 'nt-h', 'Answered'), ul); }
  if (parts.length !== list.children.length || parts.some((p, i) => p !== list.children[i])) {
    const at = document.activeElement, held = at && list.contains(at) ? at : null, caret = held && held.tagName === 'TEXTAREA' ? [held.selectionStart, held.selectionEnd] : null, y = scrollY;
    list.replaceChildren(...parts); if (held && held.id && $(held.id)) { const f = $(held.id); f.focus({ preventScroll: true }); if (caret) f.setSelectionRange(...caret); scrollTo(0, y); }
  }
  counted(page, open.length); icons();
}
/* The counts: on the page's tab, on its card at the top of the home page, on each system and on the notification cards. */
function counted(page, n) {
  const badge = $('n-' + page); badge.textContent = n; badge.hidden = !n; $('need-' + page).hidden = false;
  need(page, n ? 'live' : 'calm', n, n ? page === 'alerts' ? plural(n, 'A problem needs your answer.', 'Problems need your answer.') : plural(n, 'A request waits for your yes or no.', 'Requests wait for your yes or no.') : page === 'alerts' ? 'Nothing needs you.' : 'Nothing waits for your approval.');
  const by = p => waiting(p).flatMap(ownersOf).reduce((m, slug) => m.set(slug, (m.get(slug) || 0) + 1), new Map()), mine = by(page), both = NOTICES.map(by);
  all(`[data-card="${page}"]`).forEach(g => { const v = g.closest('[data-view], [data-cell]'), n = (v && mine.get(v.dataset.view || v.dataset.cell)) || 0, name = page === 'alerts' ? 'Alerts' : 'Approvals'; g.querySelector('.card-n').textContent = n || ''; g.setAttribute('aria-label', name + (n ? `, ${n} waiting` : ', none waiting')); g.classList.toggle('live', !!n); });
  cards.forEach(c => { const n = both.reduce((s, m) => s + (m.get(c.dataset.open) || 0), 0), row = c.querySelector('.card-f'), old = row.querySelector('.f-wait'); if (old) old.remove(); if (n) { const f = say('span', 'fact f-wait', n + ' Waiting'); f.prepend(icon('bell')); row.append(f); } });
}
function openNotices(page, slug, to = go) { only[page] = slug; if (notices[page]) drawNotices(page); to(page); }
function pressCard(e) {
  const g = e.target.closest && e.target.closest('[data-card]'); if (!g || g.closest('.stage') || (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ')) return;
  e.preventDefault(); openNotices(g.dataset.card, g.closest('.view').dataset.view);
}
document.addEventListener('click', pressCard); document.addEventListener('keydown', pressCard);
// The tab and the card on the home page lead to every item, not to the one system a chart's card narrowed the page to.
document.addEventListener('click', e => { const a = e.target.closest('.tabs a, a.need'), page = a && a.dataset.open; if (NOTICES.includes(page) && only[page]) { only[page] = ''; drawNotices(page); } }, true);
moreViews.push(['alerts', 'Alerts', 'Problems only you can settle', 'bell'], ['approvals', 'Approvals', 'Requests that wait for your yes or no', 'circle-check']);
moreGroups.push(...NOTICES.map(page => () => [page === 'alerts' ? 'Alerts' : 'Approvals', waiting(page).map(d => ({ icon: page === 'alerts' ? 'bell' : 'circle-check', name: titleOf(d), meta: nameOf(d.v.system), k: `${titleOf(d)} ${nameOf(d.v.system)} ${d.id}`.toLowerCase(), run: () => openNotices(page, '') }))]));
(async () => {
  const says = (page, text) => { $('list-' + page).replaceChildren(blank('cloud-off', text)); $('n-' + page).hidden = true; icons(); };
  const store = await noticeStore;
  if (!store) { NOTICES.forEach(p => says(p, `This copy of the page cannot show ${p}. Run systemizer serve to open the index with them.`)); return; }
  const slow = setTimeout(() => NOTICES.forEach(p => { if (!notices[p]) says(p, 'These are taking a long time to load.'); }), 10000);
  store.watch((page, docs) => { const lost = $('lost-' + page); if (!lost.hidden) lost.hidden = true; notices[page] = docs; if (NOTICES.every(p => notices[p])) clearTimeout(slow); drawNotices(page); },
    page => { if (notices[page]) $('lost-' + page).hidden = false; else says(page, 'These could not be read. Open this page again later.'); });
})();
