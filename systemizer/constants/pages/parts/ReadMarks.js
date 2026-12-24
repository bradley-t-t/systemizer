/* Tags: New for a system this reader has never opened, Updated for one whose mark changed since they last did. What they have
   seen is a mark per system, kept in this browser at once and, where the page reaches its store, for them on every device. */
const marked = items.filter(i => i.dataset.mark), KEY = 'systems-index-seen';
let undo = null, undoing = 0, unread = 0;
/* A mark is the date of a system's newest recorded change. One kept as a fingerprint of its text counts as read,
   and null is one an Undo took back to New, since the store's update can change a mark but not remove it. */
const dated = marks => { marked.forEach(i => { if (/^[0-9a-f]{12}$/.test(marks[i.dataset.open])) marks[i.dataset.open] = i.dataset.mark; }); return marks; };
let seen = null, store = null, saving = Promise.resolve(), looked = null;
const opened = new Set(), early = {};  // What this page changed before the store answered.
const inBrowser = () => { try { const kept = JSON.parse(localStorage.getItem(KEY) || 'null'); return kept && typeof kept === 'object' ? dated(kept) : null; } catch (e) { return null; } };
seen = inBrowser();
function state(i) {
  if (!seen) return '';
  if (!Object.hasOwn(seen, i.dataset.open) || seen[i.dataset.open] === null) return 'New';
  return seen[i.dataset.open] === i.dataset.mark ? '' : 'Updated';
}
function tag() {
  let n = 0;
  marked.forEach(i => { const s = state(i), t = i.querySelector('.tag'); t.textContent = s; t.hidden = !s; i.dataset.fresh = s ? '1' : ''; if (s) n++;
    const row = rows.get(i.dataset.open), dot = row.querySelector('.new');
    if (!s && dot) dot.remove(); else if (s && !dot) { const d = say('span', 'new'); d.append(say('span', 'sr', s)); row.append(d); }
  });
  unread = n;
  if (!n && !walk.size) filter.changed = false;
  need('changed', n ? 'live' : 'calm', n, n ? 'New or updated since you last looked.' : 'You have seen every change.');
  find();
}
/* Mark All as Read: every tag clears at once, and for ten seconds the same button takes it back. */
function reads() {
  all('.read').forEach(b => { b.textContent = undo ? 'Undo' : 'Mark All as Read'; b.hidden = !undo && (!unread || (b.id === 'dir-read' && !filter.changed)); });
}
function readAll() {
  clearTimeout(undoing);
  let changed;
  if (undo) { changed = undo.map(([slug]) => slug); undo.forEach(([slug, was]) => { seen[slug] = was ?? null; }); undo = null; }
  else {
    undo = marked.filter(state).map(i => [i.dataset.open, seen[i.dataset.open]]);
    changed = undo.map(([slug]) => slug);
    marked.forEach(i => { seen[i.dataset.open] = i.dataset.mark; });
    walk.clear(); undoing = setTimeout(() => { undo = null; reads(); }, 10000);
  }
  keep(changed); tag();
}
document.addEventListener('click', e => { if (e.target.closest('.read') && seen) readAll(); });
// Other tabs and devices keep marks here too, so only the ones this page changed are written over what is kept now.
function keep(slugs) {
  const marks = Object.fromEntries(slugs.map(slug => [slug, seen[slug]])), whole = { ...seen }, at = store;
  try { localStorage.setItem(KEY, JSON.stringify({ ...(inBrowser() || whole), ...marks })); } catch (e) { /* Kept in the store only, or this visit only. */ }
  if (!at) { Object.assign(early, marks); return; }
  saving = saving.then(() => save(at, marks, whole)).catch(() => { /* A reader who cannot write keeps the browser's copy. */ });
}
// An update merges into the document but needs it to exist, and a set replaces all of it. So the first write takes the
// document's lease and looks once more before it sets; a page refused the lease updates what the holder made.
async function save(at, marks, whole) {
  const holder = Math.random().toString(36);
  for (let tries = 0, held = false; tries < 8; tries++) {
    try { return await at.update({ marks }); } catch (e) { if (e.code !== 'invalid_argument') throw e; }
    if (held) return at.set({ marks: whole });
    held = (await at.acquire({ holder, ttlMs: 10000 })).acquired;
    if (!held) await late(2000);
  }
}
function saw(view) {
  if (view === looked) return;
  looked = view;
  const slug = view.dataset.view, item = marked.find(i => i.dataset.open === slug);
  if (!item) return;
  const s = state(item), t = view.querySelector('.change .tag'), tab = view.querySelector('[data-tab="changed"]');
  if (t) { t.textContent = s; t.hidden = !s; }
  if (tab) { all('.new', tab).forEach(d => d.remove()); if (s === 'Updated') { const d = say('span', 'new'); d.append(say('span', 'sr', 'Updated')); tab.append(d); } }
  if (!seen) { opened.add(slug); return; }
  if (seen[slug] === item.dataset.mark) return;
  seen[slug] = item.dataset.mark; keep([slug]); tag();
}
function settle(kept) {
  const own = inBrowser() || seen, mine = own && { ...own, ...early }, read = dated({ ...kept }), now = Object.fromEntries(marked.map(i => [i.dataset.open, i.dataset.mark]));
  if (!mine && !kept) seen = { ...now };  // The first visit anywhere counts every system as seen, so nothing opens tagged.
  else {
    seen = {};
    new Set([...Object.keys(mine || {}), ...Object.keys(kept || {})]).forEach(slug => {
      const a = read[slug], b = (mine || {})[slug];
      seen[slug] = a === now[slug] || b === now[slug] ? now[slug] : (a ?? b ?? null);
    });
  }
  opened.forEach(slug => { if (now[slug]) seen[slug] = now[slug]; });
  opened.clear();
  try { localStorage.setItem(KEY, JSON.stringify(seen)); } catch (e) { /* Nothing kept. */ }
  // Only read marks are sent: an older one could cover what another device read since this page asked.
  const changed = Object.keys(now).filter(slug => seen[slug] === now[slug] && seen[slug] !== (kept || {})[slug]);
  if (changed.length) keep(changed);
  tag();
}
(async () => {
  let kept = null;
  try {
    const [db, user] = await Promise.all([dbReady, reach('user')]);
    const id = db && user ? await Promise.race([user.id(), late(10000)]) : null;
    if (id) {
      const at = db.doc(`data/users/${id}/seen`), snap = await Promise.race([at.get(), late(10000)]);
      if (snap) { store = at; const body = snap.exists ? snap.data() : null; if (body && body.marks && typeof body.marks === 'object') kept = body.marks; }
    }
  } catch (e) { store = null; kept = null; }
  settle(kept);
})();
if (seen) tag(); else find();
