/* A new version of the page takes over a copy that is open. The old copy hands over where the reader was and what they had
   typed, and the new one starts there. Only a Claude artifact does this; anywhere else a page starts fresh. */
const hot = window.claude && window.claude.hot, handed = (hot && hot.data) || {}, field = { ...handed.field };
const plates = view => all('.plate', view), frames = view => all('.canvas', view);
if (hot && hot.snapshot) hot.snapshot(() => {
  if (!shown) return handed;
  lastY = scrollY; mind();
  const at = document.activeElement, typing = at && at.id && at.matches('input[type="text"], textarea'), self = net.querySelector('.node.self'), flip = shown.querySelector('[data-flip][aria-pressed="true"]');
  return {
    view: shown.dataset.view, places: [...left].map(([v, p]) => [v.dataset.view, p]), across: frames(shown).map(c => c.scrollLeft),
    filter: { ...filter }, words: ftext.value, walk: [...walk], pick: self ? self.dataset.pick : '', flip: flip ? flip.dataset.flip : '',
    only: { ...only }, drafts: [...drafts], open: [...reopened, ...[...sheets].map(([key, s]) => [key, s.box.open])],
    rail: rail.classList.contains('out'), search: palette.open ? pq.value : null,
    stage: world && { view: big ? big.closest('.view').dataset.view : '', plate: big ? plates(big.closest('.view')).indexOf(big) : 0, on: world.on ? world.on.slug : '', w: world.w, h: world.h, cam: { ...cam } },
    field: typing ? { id: at.id, a: at.selectionStart, b: at.selectionEnd } : { ...field },
  };
});
// What the views are drawn from goes back before the first one shows. A system or category that is gone is left out.
if (handed.view) {
  handed.places.forEach(([v, p]) => { if (views.has(v)) left.set(views.get(v), p); });
  Object.assign(filter, handed.filter); if (!cats.some(c => c.dataset.cat === filter.cat)) filter.cat = '';
  ftext.value = handed.words; handed.walk.forEach(slug => walk.add(slug));
  Object.assign(only, handed.only); handed.drafts.forEach(([key, words]) => drafts.set(key, words)); handed.open.forEach(([key, open]) => reopened.set(key, open));
}
function typeOn() {
  const f = field.id && $(field.id); if (!f) return;
  f.focus({ preventScroll: true }); try { f.setSelectionRange(field.a, field.b); } catch (e) { /* The field takes no caret. */ }
  if (document.activeElement === f) delete field.id;
}
// Alerts and approvals come from the store a moment later, and the page is only then as long as it was.
let landing = handed.view;
function landed(page) {
  if (landing !== page || shown.dataset.view !== page) return;
  landing = ''; const p = left.get(shown); if (p) scrollTo(0, p.y);
  typeOn();
}
function carryOn() {
  if (!handed.view) { show(here()); return; }
  show(views.has(handed.view) ? handed.view : here());
  const y = scrollY;
  if (handed.pick && handed.view === 'network') { pick(handed.pick); scrollTo(0, y); }
  if (handed.flip && shown.querySelector('.plate.was[data-ready]')) turn(shown, handed.flip);
  if (shown.dataset.view === handed.view) frames(shown).forEach((c, i) => { if (handed.across[i]) { c.dataset.met = '1'; c.scrollLeft = handed.across[i]; } });
  if (handed.rail) drawer(true);
  const s = handed.stage, from = s && views.get(s.view), plate = from && plates(from)[s.plate];
  if (s && (plate || !s.view)) {
    enlarge(plate || null, plate && plate.parentElement.querySelector('.grow'));
    if (world.all && s.on !== (world.on ? world.on.slug : '')) { if (world.by.has(s.on)) visit(s.on, true); else choose1(null); }
    if (world.w === s.w && world.h === s.h) move(s.cam.x, s.cam.y, s.cam.k, true);
  }
  if (typeof handed.search === 'string') { search(); pq.value = handed.search; look(); }
  typeOn();
}
