/* The flow, drawn: what FlowModel.js works out, on the chart that is open. A thing is a solid dot in the pipe of a flow, and what
   a loop finds or says is a ring on its thin line. A ring runs once round a box's mark while the box acts, and never gets
   round the mark of a missing loop. A gate shows its yes or its no in its mark, and the stock's level follows its count. */
const FLOW = 'systems-index-flow', SVG = 'http://www.w3.org/2000/svg';
let paused = calm.matches, run = null, cued = 0, live = null;  // live: the chart that plays at full screen.
const lived = new WeakMap();  // Each chart's system, so it goes on from where the reader left it.
try { const kept = localStorage.getItem(FLOW); if (kept) paused = kept === 'off'; } catch (e) { /* It plays unless motion is reduced. */ }
function playing() {
  if (!$('zoom').hidden) return live;
  const svg = document.querySelector('.view.on .plate:not(.was) > .canvas > svg'), panel = svg && svg.closest('.panel');
  return panel && !panel.classList.contains('on') ? null : svg;
}
const drawn = (tag, attrs) => { const e = document.createElementNS(SVG, tag); Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v)); return e; };
// A system runs whole, whatever the reader hides: a switch only takes boxes and arrows out of sight.
function systemOf(svg) {
  const old = lived.get(svg); if (old) return old;
  // A notification card does nothing of its own in the system, so it is left out and stays still.
  const groups = all('[data-n]:not([data-card])', svg), paths = new Map(all('[data-from]', svg).map(p => [p.dataset.e, p]));
  const arrows = [...paths].map(([e, { dataset: d }]) => ({ e, from: d.from, to: d.to, way: d.way, no: d.no }));
  const boxes = groups.map(({ dataset: d }) => ({ id: d.n, kind: d.kind, host: d.host, within: d.in }));
  const model = flowModel({ boxes, arrows, keep: svg.querySelector('[data-keep]').dataset.keep });
  const now = { paths, model, arrows, groups: new Map(groups.map(g => [g.dataset.n, g])), level: model.held.length / TANK };
  lived.set(svg, now); return measured(now);
}
// How fast a thing goes hangs on how long its arrow is, which a new layout changes.
function measured(r) { r.arrows.forEach(a => { a.long = r.paths.get(a.e).getTotalLength(); }); return r; }
function plan(svg) {
  const layer = drawn('g', { class: 'flow' }), first = svg.querySelector('[data-n]');
  // Things go behind the boxes and under the labels, as the arrows do.
  if (first) first.before(layer);
  return { ...systemOf(svg), svg, layer, dots: new Map(), rings: new Map(), signs: new Map(), last: 0, in: 0 };
}
/* The level of a stock: how much of its tank is filled, up from the bottom. Its words stand above the tank and the rows inside it below. */
function fill(g, share) {
  const bar = g && g.querySelector(':scope > .level'), wall = g && g.querySelector(':scope > rect'); if (!bar) return;
  const rows = all('[data-in]', g.parentNode).some(r => r.dataset.in === g.dataset.n && !r.classList.contains('gone')), tank = g.querySelector(':scope > .tank'), top = +tank.getAttribute('y');
  const low = rows ? +bar.dataset.low : +wall.getAttribute('y') + +wall.getAttribute('height') - 5, tall = Math.max(0, Math.min(1, share)) * (low - top);
  tank.setAttribute('height', (low - top).toFixed(1));
  bar.setAttribute('y', (low - tall).toFixed(1)); bar.setAttribute('height', tall.toFixed(1)); bar.setAttribute('rx', Math.min(9, tall / 2).toFixed(1));
}
const TICKS = { yes: 'M-4 .4l2.7 2.9L4.2-3', no: 'M-3.2-3.2l6.4 6.4M3.2-3.2l-6.4 6.4' };
function paint(r) {
  const { model, paths, layer, groups, dots, rings, signs } = r, t = model.t, stillOn = new Set(model.movers);
  layer.setAttribute('opacity', Math.min(1, r.in / 0.5));
  dots.forEach((e, m) => { if (!stillOn.has(m)) { e.remove(); dots.delete(m); } });
  model.movers.forEach(m => {
    const p = paths.get(m.a.e); let e = dots.get(m);
    if (!e) {
      e = drawn('circle', { r: m.thing ? 4.4 : 3.6 }); const hue = (m.hue ? paths.get(m.hue.e) : p).style.stroke;
      e.style.cssText = m.thing ? `fill:${hue};stroke:var(--label);stroke-width:1.2` : `fill:var(--label);stroke:${hue};stroke-width:2`;
      layer.append(e); dots.set(m, e);
    }
    const at = p.getPointAtLength(m.at * p.getTotalLength());
    e.setAttribute('cx', at.x.toFixed(1)); e.setAttribute('cy', at.y.toFixed(1));
    // What sets out from a missing loop is gone before it gets there.
    e.setAttribute('opacity', p.matches('.swap, .gone') ? 0 : m.short ? Math.max(0, Math.min(1, (0.6 - m.at) / 0.3)).toFixed(2) : 1);
  });
  model.acts.forEach((a, id) => {
    const g = groups.get(id), mark = g && g.querySelector(':scope > circle'); if (!mark) return;
    let ring = rings.get(id); const long = a.till - a.from, part = Math.min(1, (t - a.from) / long), over = Math.max(0, t - a.till);
    if (over > 0.6) { if (ring) ring.setAttribute('opacity', 0); return; }
    if (!ring) {
      const [cx, cy] = [mark.getAttribute('cx'), mark.getAttribute('cy')], paints = mark.style;
      ring = drawn('circle', { class: 'flow', cx, cy, r: +mark.getAttribute('r') + 2.9, fill: 'none', pathLength: 1, transform: `rotate(-90 ${cx} ${cy})`, 'stroke-width': 1.6, 'stroke-linecap': 'round' });
      ring.style.stroke = paints.fill === 'none' ? paints.stroke : paints.fill; mark.after(ring); rings.set(id, ring);
    }
    ring.setAttribute('stroke-dasharray', `${(ease(part) * (a.short ? 0.6 : 1)).toFixed(3)} 2`);
    ring.setAttribute('opacity', (Math.min(1, (t - a.from) / 0.2) * (1 - over / 0.6)).toFixed(2));
  });
  model.verdicts.forEach((v, id) => {
    const g = groups.get(id), mark = g && g.querySelector(':scope > circle'); if (!mark) return;
    let sign = signs.get(id);
    if (!sign) {
      sign = drawn('g', { class: 'flow', transform: `translate(${mark.getAttribute('cx')} ${mark.getAttribute('cy')})` });
      const disc = drawn('circle', { r: +mark.getAttribute('r') + 0.5 }), line = drawn('path', { fill: 'none', 'stroke-width': 2, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' });
      disc.style.fill = 'var(--loop)'; line.style.stroke = 'var(--label)'; sign.append(disc, line); g.append(sign); signs.set(id, sign);
    }
    sign.lastChild.setAttribute('d', TICKS[v.yes ? 'yes' : 'no']);
    sign.setAttribute('opacity', Math.max(0, Math.min(1, (t - v.at) / 0.15, (1.7 - t + v.at) / 0.3)).toFixed(2));
  });
  groups.forEach(g => { if (g.dataset.kind === 'stock') fill(g, r.level); });
}
function tick(now) {
  const me = run; if (!me || paused) return;
  const dt = me.last ? Math.min(0.1, (now - me.last) / 1000) : 0; me.last = now; me.in += dt;
  me.model.step(dt);
  // The level eases to the count, so it rises and falls and never jumps.
  me.level += (me.model.held.length / TANK - me.level) * (1 - Math.exp(-dt / 0.3)); lived.get(me.svg).level = me.level;
  paint(me); me.frame = requestAnimationFrame(tick);
}
function halt() { if (run) { cancelAnimationFrame(run.frame); all('.flow', run.svg).forEach(e => e.remove()); run = null; } }
// A chart wider than its frame opens on its stock, the box it is about.
function centered(svg) {
  const frame = svg.parentNode, stock = svg.querySelector('[data-kind="stock"]');
  if (!stock || frame.dataset.met || !frame.matches('.canvas') || !frame.clientWidth) return;
  frame.dataset.met = '1'; const at = stock.getBoundingClientRect(), room = frame.getBoundingClientRect();
  frame.scrollLeft += at.left + at.width / 2 - room.left - room.width / 2;
}
function follow(r, from) {
  if (run !== r) return;
  measured(r); if (paused) paint(r);
  if (performance.now() - from < TIME + 100) requestAnimationFrame(() => follow(r, from));
}
// Whatever changes the chart on screen calls this. On the chart that already runs, the flow just goes on along the new arrows.
function cue() {
  cancelAnimationFrame(cued);
  if (run && run.svg.isConnected && run.svg === playing()) { follow(run, performance.now()); return; }
  halt();
  cued = requestAnimationFrame(() => { const svg = playing(); if (svg) centered(svg); if (svg && !paused) { run = plan(svg); run.frame = requestAnimationFrame(tick); } });
}
const players = [];
function player() { const b = button('play', ''); b.addEventListener('click', () => pause(!paused, true)); players.push(b); return b; }
function pause(to, chosen) {
  paused = to;
  if (chosen) try { if (paused === calm.matches) localStorage.removeItem(FLOW); else localStorage.setItem(FLOW, paused ? 'off' : 'on'); } catch (e) { /* The choice lasts this visit only. */ }
  players.forEach(b => { b.replaceChildren(icon(paused ? 'play' : 'pause'), say('span', '', paused ? 'Play' : 'Pause')); b.title = paused ? 'Play the animation' : 'Pause the animation'; b.setAttribute('aria-label', b.title); });
  icons();
  if (paused) { if (run) { cancelAnimationFrame(run.frame); run.last = 0; } } else if (run && run.svg === playing()) run.frame = requestAnimationFrame(tick); else cue();
}
calm.addEventListener('change', () => { let kept = null; try { kept = localStorage.getItem(FLOW); } catch (e) { /* Nothing kept. */ } if (!kept) pause(calm.matches); });

function switched() {
  all('.chip').forEach(c => c.setAttribute('aria-pressed', String(!off.has(c.dataset.kind))));
  try { localStorage.setItem('systems-index-off', JSON.stringify([...off])); } catch (e) { /* The choice lasts this visit only. */ }
  charts.forEach(c => lay(c, ready && !calm.matches && !!c.p.closest('.view.on')));
  ready = true;
}
document.addEventListener('click', e => {
  const chip = e.target.closest('.chip');
  if (!chip) return;
  const k = chip.dataset.kind;
  if (off.has(k)) off.delete(k); else off.add(k);
  switched();
});
// A copy has ids of its own: an arrowhead is not drawn from an original that is hidden.
function copyOf(svg) {
  const copy = svg.cloneNode(true), end = '-c' + (++copies);
  all('.spot', copy).forEach(e => e.classList.remove('spot')); all('.flow', copy).forEach(e => e.remove());
  all('[id]', copy).forEach(e => { e.id += end; });
  all('*', copy).forEach(e => ['style', 'marker-end'].forEach(k => { const v = e.getAttribute(k); if (v && v.includes('url(')) e.setAttribute(k, v.replace(/url\((["']?)#([^)"']+)\1\)/g, `url(#$2${end})`)); }));
  return copy;
}
