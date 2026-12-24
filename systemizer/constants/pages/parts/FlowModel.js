/* What goes on in a system, worked out from its chart alone, with nothing drawn. A thing moves only along the flow. It leaves a
   box once it has reached it and the box has acted, and where several ways lead on it takes one of them. The stock counts
   what has come in and not gone out. A feedback loop acts when the box it reads does, while the flow goes on. The chart does
   not say how fast things move or how many a gate refuses, so those are the same made-up numbers on every chart (PACE). */
const PACE = { thing: 105, word: 150, act: 0.9, judge: 1, think: 0.8, apart: 0.45, gaps: [1.4, 1.4, 1.4, 7.8], take: 2.7, rest: 0.9, look: 4.7 };
// How many things fill a stock's tank, how many it holds before the first one comes in, and the most on a chart at once.
const TANK = 8, FIRST = { low: 2, high: 5, moving: 3 }, CROWD = 16;
// How many things a stock keeps back, so its level shows: nothing says a real one ever runs empty.
const FLOOR = { low: 1, high: 3, moving: 2 };
// The most loops that read one box each time it acts; the rest take the next turns.
const READERS = 3;

/* `boxes` are { id, kind, host, within }: the box a tool is docked to, and the box a row sits in. `arrows` are { e, from, to, way,
   no, long }: `no` is what a gate does with what it turns back, and `long` its length. `tell` hears of each thing that happens. */
function flowModel({ boxes, arrows, keep, tell = () => {} }) {
  const box = new Map(boxes.map(b => [b.id, b])), all = f => arrows.filter(f);
  const flows = all(a => a.way === 'flow'), words = all(a => a.way === 'info' && !a.no), misses = all(a => a.way === 'miss');
  const group = (list, end) => { const m = new Map(boxes.map(b => [b.id, []])); list.forEach(a => m.get(a[end]).push(a)); return id => m.get(id) || []; };
  const on = group(flows, 'from'), into = group(flows, 'to'), says = group(words, 'from'), hears = group(words, 'to');
  const missing = id => misses.filter(a => a.from === id || a.to === id), turns = new Map(all(a => a.no).map(a => [a.from, a]));
  const stock = (boxes.find(b => b.kind === 'stock') || {}).id, inFlow = id => id === stock || on(id).length + into(id).length > 0;
  const isCheck = id => box.get(id).kind === 'check';
  // A tool no other part sets going starts what it does itself: it acts when the box it serves acts.
  const helper = id => !inFlow(id) && says(id).some(a => inFlow(a.to)) && (!isCheck(id) || !hears(id).length) && hears(id).every(a => isCheck(a.from));
  const inside = id => boxes.filter(b => b.within === id || b.host === id).map(b => b.id);
  // The flow starts where nothing flows in. A feedback loop that starts one has to notice something first, if anything can reach it.
  const starts = boxes.filter(b => b.id !== stock && on(b.id).length && !into(b.id).length).map(b => b.id);
  const reached = from => { const seen = new Set(from), todo = [...from]; while (todo.length) { const id = todo.pop(); [...on(id), ...says(id)].forEach(a => { if (!seen.has(a.to)) { seen.add(a.to); todo.push(a.to); } }); } return seen; };
  const prompted = new Set(starts.filter(id => isCheck(id) && hears(id).length));
  for (const id of [...prompted]) if (!reached([...starts.filter(s => !prompted.has(s)), ...boxes.map(b => b.id).filter(helper)]).has(id)) prompted.delete(id);
  // What nothing sets going, straight or through other boxes, looks for itself from time to time.
  const alone = [], waits = b => !inFlow(b.id) && says(b.id).length && !reached([...boxes.map(o => o.id).filter(id => inFlow(id) || helper(id)), ...alone]).has(b.id);
  for (;;) {
    const left = boxes.filter(waits), first = left.find(b => !hears(b.id).length) || left.find(b => b.kind === 'check') || left[0];
    if (!first) break;
    alone.push(first.id);
  }
  const clocked = starts.filter(id => !prompted.has(id)), gates = boxes.filter(b => b.kind === 'gate').map(b => b.id);
  // In a circle that nothing flows into, the stock is where the flow starts.
  const circle = !!stock && !clocked.some(id => reached([id]).has(stock));

  const s = { t: 0, movers: [], acts: new Map(), verdicts: new Map(), held: [], fed: circle, due: [] };
  const count = new Map(), nth = key => { const n = count.get(key) || 0; count.set(key, n + 1); return n; };
  let made = 0, nextStart = 0.4, nextTake = 0, nextLook = 1.5, came = -9;
  const thing = () => ({ id: ++made, turned: new Set(), by: new Map() });
  if (stock) for (let i = 0; i < FIRST[keep]; i++) s.held.push(thing());
  const later = (wait, run) => { const at = s.t + wait; let i = s.due.length; while (i && s.due[i - 1].at > at) i--; s.due.splice(i, 0, { at, run }); };

  function act(id, long, short) {
    const now = s.acts.get(id); if (now && now.till > s.t) return;
    s.acts.set(id, { from: s.t, till: s.t + long, short }); tell('acts', { id, short });
    // With a box act what is docked to it and the loops inside it. What is missing sets out and gets nowhere.
    inside(id).forEach((n, i) => later(0.15 + i * 0.3, () => act(n, long, ['miss', 'nogate'].includes(box.get(n).kind))));
    missing(id).forEach(a => { if (!s.movers.some(m => m.a === a)) { const lone = a.from === id ? a.to : a.from; if (box.get(lone).kind === 'miss') act(lone, long, true); send(a, { short: true }); } });
  }
  const send = (a, more) => { s.movers.push({ a, at: 0, ...more }); tell(more.thing ? 'leaves' : more.short ? 'fails' : 'says', { a, ...more }); };
  // A box on the flow acts, and is helped by the tools that serve it.
  function stir(id, long) {
    act(id, long, box.get(id).kind === 'nogate');
    let wait = long;
    words.filter(a => a.to === id && helper(a.from)).forEach(a => {
      if (s.movers.some(m => m.a === a)) return;
      act(a.from, PACE.think); send(a, { seen: new Set([a]) }); wait = Math.max(wait, a.long / PACE.word + 0.3);
      read(a.from, b => !inFlow(b.to));
    });
    return wait;
  }
  // The loops that read a box take their turns in the order the entry lists them.
  function read(id, which = () => true) {
    const list = says(id).filter(which); if (!list.length) return;
    const from = list.length > READERS ? nth('read ' + id) * READERS : 0;
    list.slice(0, READERS).forEach((_, i) => { const a = list[(from + i) % list.length]; later(i * PACE.apart, () => { if (!s.movers.some(m => m.a === a)) send(a, { seen: new Set([a]), first: true }); }); });
  }
  function hear({ a, seen, first }) {
    const id = a.to; tell('hears', { id, a });
    if (prompted.has(id)) { if (room()) begin(id); else act(id, PACE.think); return; }
    act(id, PACE.think);
    if (inFlow(id) || helper(id)) return;
    // A loop looks each time and finds something to put right every other time.
    if (isCheck(id) && first && nth('look ' + id) % 2) { tell('is content', { id }); return; }
    later(PACE.think, () => says(id).filter(o => !seen.has(o)).forEach((o, i) => later(i * PACE.apart, () => { if (!s.movers.some(m => m.a === o)) send(o, { seen: seen.add(o) }); })));
  }
  const room = () => s.held.length + s.movers.filter(m => m.thing && reached([m.a.to]).has(stock)).length < TANK - 1 && s.movers.filter(m => m.thing).length < CROWD;
  const onward = (id, item) => { const ways = on(id), a = item.by.get(id) || ways[nth('way ' + id) % ways.length]; item.by.delete(id); return a; };
  const work = (id, item) => later(stir(id, PACE.act), () => { if (on(id).length) { const a = onward(id, item); item.by.set(id, a); send(a, { thing: item }); } else tell('ends', { id, item }); read(id); });
  const begin = id => { const item = thing(); tell('starts', { id, item }); work(id, item); };

  function land({ a, thing: item, back }) {
    const id = a.to, { kind } = box.get(id); tell('arrives', { id, a, item, back });
    if (id === stock) { s.held.push(item); if (!back) item.turned.clear(); s.fed = true; came = s.t; item.by.clear(); stir(id, PACE.act); read(id); }
    else if (kind === 'gate') {
      stir(id, PACE.judge); read(id);
      later(PACE.judge, () => {
        // What it turned back once comes again put right, and passes.
        const no = turns.get(id), stop = no && !item.turned.has(id) && (nth('gate ' + id) + gates.indexOf(id)) % 3 === 1;
        s.verdicts.set(id, { at: s.t, yes: !stop }); tell('decides', { id, item, yes: !stop });
        if (stop) { item.turned.add(id); send(no, { thing: item, back: true, hue: a }); } else send(onward(id, item), { thing: item });
      });
    } else if (kind === 'nogate' || kind === 'valve') { stir(id, PACE.act); send(onward(id, item), { thing: item }); }
    // A thing refused where it started goes no further. One sent back or held is worked on again and comes again.
    else if (back && !into(id).length && a.no === 'refuses') { act(id, PACE.act); tell('ends', { id, item }); }
    else { if (!back) item.by.delete(id); work(id, item); }
  }

  s.step = dt => {
    const end = s.t + dt;
    while (s.due.length && s.due[0].at <= end) { const { at, run } = s.due.shift(); s.t = Math.max(s.t, at); run(); }
    s.t = end;
    const done = [];
    s.movers.forEach(m => { m.at += (m.thing ? PACE.thing : PACE.word) * dt / Math.max(1, m.a.long); if (m.at >= (m.short ? 0.6 : 1)) done.push(m); });
    if (done.length) { s.movers = s.movers.filter(m => !done.includes(m)); done.forEach(m => { if (m.thing) land(m); else if (!m.short) hear(m); }); }
    if (clocked.length && s.t >= nextStart) { nextStart = s.t + PACE.gaps[nth('gap') % PACE.gaps.length]; if (room()) begin(clocked[nth('start') % clocked.length]); }
    if (alone.length && s.t >= nextLook) { nextLook = s.t + PACE.look; const id = alone[nth('alone') % alone.length]; act(id, PACE.think); read(id); }
    // Nothing leaves the stock before something has come in. What should be kept low goes as fast as it can, and what should be kept high runs down slowly.
    if (stock && s.fed && s.held.length > (circle ? 0 : FLOOR[keep]) && s.t >= nextTake && s.t >= came + PACE.rest && on(stock).length) {
      const item = s.held.shift(), a = onward(stock, item), slow = keep === 'high' ? s.held.length > 4 ? 1 : 2.4 : 1;
      nextTake = s.t + PACE.take * slow / (1 + gates.filter(g => (turns.get(g) || {}).to === stock).length / 3); tell('is taken', { id: stock, item }); send(a, { thing: item });
    }
  };
  return s;
}
