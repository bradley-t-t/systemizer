/* The Alerts and Approvals pages: each item that waits, with its answers, and the ones answered lately. */
const only = { alerts: '', approvals: '' }, drafts = new Map(), sheets = new Map(), reopened = new Map();  // only: the one system a page is narrowed to. reopened: what was open or closed in the copy this one took over from.
const cardOf = slug => cards.find(c => c.dataset.open === slug);
// A job with no chart of its own is named by its id, so the id is written as a name.
const nameOf = slug => {
  const c = cardOf(slug), id = String(slug || '');
  return c ? c.dataset.name : /^[a-z0-9]+(-[a-z0-9]+)*$/.test(id) ? id.split('-').map(w => w[0].toUpperCase() + w.slice(1)).join(' ') : id;
};
// An item belongs to the system it is about and to the one that raised it, which is `by` when that is another.
const ownersOf = d => [...new Set([d.v.system, d.v.by].filter(Boolean))];
const link = (text, url) => { const a = say('a', '', text); a.href = url; return a; };
// Where an item comes from, under what it says.
function source(d) {
  const p = say('p', 'nt-s');
  if (cardOf(d.v.system)) { const a = link('Open ' + nameOf(d.v.system), '#' + d.v.system); a.dataset.open = d.v.system; p.append(a); }
  if (/^https:\/\//.test(d.v.url || '')) { const a = link('More on This', d.v.url); a.target = '_blank'; a.rel = 'noopener noreferrer'; a.append(icon('external-link')); p.append(a); }
  if (d.v.by && d.v.by !== d.v.system) p.append(say('span', '', 'Reported by ' + nameOf(d.v.by)));
  return p;
}
// What was tried before it came to the owner. An older item holds what was tried and what came of it apart.
function tries(v) {
  const more = say('details', 'nt-t'), ul = say('ul'), open = say('summary', '', 'What Was Tried'); open.prepend(icon('chevron-right')); more.append(open, ul);
  v.tried.forEach(t => { const li = say('li'); li.append(say('b', '', String(t.route || '')), say('p', '', [t.tried, t.got].filter(Boolean).join(' '))); ul.append(li); });
  return more;
}
// One item that waits: a line that says what it is, and its answers once it is open. The answers stay off while one is on its
// way, and what the reader typed outlives a redraw.
function sheet(page, d) {
  const v = d.v, box = say('details', 'nt'), key = page + '/' + d.id, note = say('p', 'nt-w'), words = say('textarea'), label = say('label', 'sr', 'Your Own Words on ' + titleOf(d)), row = say('div', 'nt-a');
  note.setAttribute('role', 'status'); words.id = label.htmlFor = 'words-' + page + '-' + d.id; words.rows = 1; words.maxLength = 1000; words.value = drafts.get(key) || '';
  const send = async answer => {
    const controls = all('button, textarea', box); controls.forEach(b => { b.disabled = true; }); note.textContent = 'Saving your answer.';
    try { await (await noticeStore).answer(page, d, answer, words.value.trim()); drafts.delete(key); }
    catch (e) { controls.forEach(b => { b.disabled = false; }); sync(); note.textContent = 'Your answer was not saved. ' + (e && /^[A-Z].*\.$/.test(e.message) ? e.message : 'Try again.'); }
  };
  let sync = () => {};
  words.addEventListener('input', () => { drafts.set(key, words.value); sync(); });
  const top = say('summary', 'nt-h'), told = say('div', 'nt-m'), body = say('div', 'nt-b'), meta = say('span', 'nt-o', [nameOf(v.system), dayOf(v.asked)].filter(Boolean).join(' · '));
  told.append(say('h2', '', titleOf(d)), say('p', '', String((page === 'alerts' ? v.harm : v.does || v.why) || ''))); top.append(icon('chevron-right'), told, meta); box.append(top, body);
  if (page === 'alerts') {
    if (v.needs) body.append(say('p', 'nt-n', String(v.needs)));
    const picks = say('ul', 'nt-p'), given = (Array.isArray(v.choices) ? v.choices : []).filter(c => c && c.label);
    [...given, { label: NOTHING, does: 'Nothing is changed, and this leaves the list.' }].forEach((c, i) => {
      const li = say('li'), b = button('nt-c', ''), head = say('b', '', String(c.label)); if (!i && given.length > 1) head.append(say('span', 'tag', 'Recommended'));
      b.append(head, say('span', '', String(c.does || ''))); b.addEventListener('click', () => send(String(c.label))); li.append(b); picks.append(li);
    });
    words.placeholder = 'Or answer in your own words';
    const own = button('btn', 'Send'); own.addEventListener('click', () => send(OWN_WORDS)); sync = () => { own.disabled = !words.value.trim(); };
    row.append(label, words, own); body.append(picks, row);
  } else {
    const facts = say('dl', 'nt-f');
    [['Why', v.does ? v.why : ''], ['Who Hears From It', v.contacts]].forEach(([name, text]) => { if (text) facts.append(say('dt', '', name), say('dd', '', String(text))); });
    if (facts.children.length) body.append(facts);
    words.placeholder = 'Add a condition or a reason (optional)';
    const yes = button('btn main', 'Approve', 'check'), no = button('btn', 'Decline', 'x'); yes.addEventListener('click', () => send('approved')); no.addEventListener('click', () => send('declined'));
    row.append(label, words, no, yes); body.append(row);
  }
  const from = source(d); body.append(note); if (from.children.length) body.append(from); if (Array.isArray(v.tried) && v.tried.length) body.append(tries(v));
  sync(); return box;
}
function past(page, d) {
  const v = d.v, li = say('li'), state = say('p', 'nt-d'), answer = page === 'alerts' ? v.answer : v.decision === 'approved' ? 'Approved' : 'Declined';
  state.append(say('b', '', String(answer)), ' · ' + (v.carried ? dayOf(v.answered || v.decided || v.carried) : 'Not acted on yet'));
  li.append(say('b', '', titleOf(d)), state, say('p', 'nt-v', [nameOf(v.system), v.words && 'Your words: ' + v.words].filter(Boolean).join(' · '))); return li;
}
function drawNotices(page) {
  const list = $('list-' + page), mine = d => !only[page] || ownersOf(d).includes(only[page]), open = waiting(page), shownNow = open.filter(mine), parts = [];
  if (only[page]) { const row = say('div', 'nt-x'), b = button('btn', 'Show All'); b.addEventListener('click', () => { only[page] = ''; drawNotices(page); }); row.append(say('p', '', 'Only ' + nameOf(only[page])), b); parts.push(row); }
  if (!shownNow.length) parts.push(blank(page === 'alerts' ? 'bell' : 'circle-check', page === 'alerts' ? 'Nothing needs you.' : 'Nothing waits for your approval.'));
  // An item that has not changed keeps the sheet it has, so a reader who is typing is left alone.
  const rows = shownNow.map(d => { const key = page + '/' + d.id, says = JSON.stringify(d.v), old = sheets.get(key); if (old && old.says === says) return old.box; const box = sheet(page, d); box.open = old ? old.box.open : reopened.get(key) ?? shownNow.length === 1; reopened.delete(key); sheets.set(key, { says, box }); return box; });
  if (rows.length) { const had = list.querySelector('.nt-g'), same = had && had.children.length === rows.length && rows.every((r, i) => r === had.children[i]), group = same ? had : say('div', 'nt-g'); if (!same) group.append(...rows); parts.push(group); }
  const live = new Set(open.map(d => page + '/' + d.id)); [...sheets.keys()].forEach(k => { if (k.startsWith(page + '/') && !live.has(k)) sheets.delete(k); });
  const when = d => String(d.v.answered || d.v.decided || ''), done = notices[page].filter(d => isAnswered(page, d.v) && mine(d)).sort((a, b) => when(b).localeCompare(when(a))).slice(0, 20);
  if (done.length) { const ul = say('ul', 'nt-l'); ul.append(...done.map(d => past(page, d))); parts.push(say('h2', 'nt-e', 'Answered'), ul); }
  if (parts.length !== list.children.length || parts.some((p, i) => p !== list.children[i])) {
    const at = document.activeElement, held = at && list.contains(at) ? at : null, caret = held && held.tagName === 'TEXTAREA' ? [held.selectionStart, held.selectionEnd] : null, y = scrollY;
    list.replaceChildren(...parts); if (held && held.id && $(held.id)) { const f = $(held.id); f.focus({ preventScroll: true }); if (caret) f.setSelectionRange(...caret); scrollTo(0, y); }
  }
  counted(page, open.length); icons(); landed(page);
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
