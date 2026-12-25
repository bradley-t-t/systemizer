/* Charts. Each carries how it lays out under every mix of switched-off kinds: boxes and labels slide to their new places,
   arrows redraw and the chart's size follows. One set of choices holds for every chart and is kept for the next visit. */
const kinds = ['system', 'check', 'miss', 'help'], TIME = 450, ease = t => 1 - (1 - t) ** 3;
const TIPS = { system: 'Boxes that stand for another system.', check: 'Feedback loops the system has. Gates always show.', miss: 'Feedback loops the system lacks.', help: 'Tools that do a job but decide nothing.' };
// How small a chart may be drawn before its frame scrolls instead.
const LEAST = 0.86;
let off = new Set(), ready = false, copies = 0;
try { off = new Set(JSON.parse(localStorage.getItem('systems-index-off') || '[]').filter(k => kinds.includes(k))); } catch (e) { /* Nothing kept. */ }
// The drawing gets a frame of its own, so a phone can scroll it while its key stays put.
all('.plate, .net .scroll').forEach(p => {
  const svg = p.querySelector(':scope > svg'); if (!svg) return;
  const c = say('div', 'canvas'); svg.before(c); c.append(svg); c.style.setProperty('--wide', svg.viewBox.baseVal.width * LEAST + 'px');
  // A side with more of the chart past it fades out and gets an arrow button, which stays in sight as the page scrolls.
  const sides = [['Show More on the Left', 'chevron-left', -1], ['Show More on the Right', 'chevron-right', 1]].map(([name, mark, by]) => {
    const b = button('btn turn', '', mark); b.setAttribute('aria-label', name); b.title = name;
    b.addEventListener('click', () => c.scrollBy({ left: by * c.clientWidth * 0.7, behavior: calm.matches ? 'auto' : 'smooth' })); return b;
  });
  const row = say('div', 'more'); row.append(...sides); c.before(row);
  const fade = () => {
    const past = [c.scrollLeft > 8, c.scrollWidth - c.clientWidth - c.scrollLeft > 8];
    ['more-l', 'more-r'].forEach((name, i) => { c.classList.toggle(name, past[i]); sides[i].classList.toggle('none', !past[i]); });
  };
  c.addEventListener('scroll', fade, { passive: true }); const seen = new ResizeObserver(fade); seen.observe(c); seen.observe(svg);
});
all('.chip').forEach(c => { if (TIPS[c.dataset.kind]) c.title = TIPS[c.dataset.kind]; });
function chartOf(p) {
  const svg = p.querySelector(':scope > .canvas > svg'), raw = p.querySelector(':scope > script.mixes');
  if (!svg || !raw) return null;
  return part(p, svg, JSON.parse(raw.textContent));
}
function part(p, svg, mixes) {
  return { p, svg, mixes, base: mixes[''], gen: 0, has: kinds.filter(k => k in mixes), head: +svg.querySelector('[data-head]').dataset.head,
    boxes: all('[data-n]', svg), arrows: all('[data-e]', svg), labels: all('[data-l]', svg) };
}
const charts = new Map(all('.plate').map(p => [p, chartOf(p)]).filter(([, c]) => c));
function shape(d) { return { d, cmd: d.replace(/-?\d*\.?\d+/g, '#'), num: (d.match(/-?\d*\.?\d+/g) || []).map(Number) }; }
function lay(c, moving, hidden = off) {
  const v = c.mixes[c.has.filter(k => hidden.has(k)).join(',')] || c.base, b = c.base, head = c.head, gen = ++c.gen;
  const tall = v.f + 14, box = c.svg.viewBox.baseVal, from = [box.width, box.height + head];
  const size = (w, h) => {
    c.svg.setAttribute('viewBox', `0 ${head} ${w.toFixed(1)} ${(h - head).toFixed(1)}`);
    c.svg.style.maxWidth = w + 'px'; c.svg.style.setProperty('--wide', w * LEAST + 'px');
  };
  c.p.classList.toggle('still', !moving);
  if (c.svg === playing()) cue();
  c.boxes.forEach(g => {
    const at = v.n[g.dataset.n], was = b.n[g.dataset.n], st = g.querySelector('.st');
    g.classList.toggle('gone', !at);
    if (g.hasAttribute('tabindex')) g.tabIndex = at ? 0 : -1;
    if (at) g.style.transform = `translate(${at[0] - was[0]}px,${at[1] - was[1]}px)`;
    if (st && at) st.textContent = v.s[g.dataset.n] ? `Step ${v.s[g.dataset.n]} · ` : '';
    // A box or row whose rows a switch hides shrinks to the rows left; its top stays put, so its words do too.
    const r = g.querySelector(':scope > rect');
    if (r && at) { r.dataset.h = r.dataset.h || r.getAttribute('height'); const h = (v.h && v.h[g.dataset.n]) || +r.dataset.h; r.setAttribute('height', h); r.style.height = h + 'px'; const bar = g.querySelector(':scope > .level');
      // The rows of a stock are switched before its level is drawn, since its tank ends above them.
      if (bar) setTimeout(() => fill(g, lived.has(c.svg) ? lived.get(c.svg).level : +bar.dataset.share)); }
  });
  c.labels.forEach(g => {
    const at = v.e[g.dataset.l], was = b.e[g.dataset.l];
    g.classList.toggle('gone', !at);
    if (at) g.style.transform = `translate(${at[1] - was[1]}px,${at[2] - was[2]}px)`;
  });
  const tweens = [];
  c.arrows.forEach(p => {
    const at = v.e[p.dataset.e];
    p.classList.remove('swap');
    p.classList.toggle('gone', !at);
    if (!at || p.getAttribute('d') === at[0]) return;
    const a = shape(p.getAttribute('d')), z = shape(at[0]);
    if (!moving) p.setAttribute('d', z.d);
    else if (a.cmd === z.cmd) tweens.push([p, a, z]);
    else {
      // A path that changes its turns fades out, takes its new course and fades back in.
      p.classList.add('swap');
      setTimeout(() => { if (c.gen === gen) { p.setAttribute('d', z.d); p.classList.remove('swap'); } }, TIME * 0.4);
    }
  });
  if (!moving) { size(v.w, tall); requestAnimationFrame(() => c.p.classList.remove('still')); return; }
  const t0 = performance.now();
  const frame = now => {
    if (c.gen !== gen) return;
    const t = Math.min(1, (now - t0) / TIME), k = ease(t);
    size(from[0] + (v.w - from[0]) * k, from[1] + (tall - from[1]) * k);
    tweens.forEach(([p, a, z]) => {
      let i = 0;
      p.setAttribute('d', t < 1 ? z.cmd.replace(/#/g, () => (a.num[i] + (z.num[i] - a.num[i++]) * k).toFixed(1)) : z.d);
    });
    if (t < 1) requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}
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
