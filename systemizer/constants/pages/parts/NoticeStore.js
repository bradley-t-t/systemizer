/* Alerts and approvals: what agents put before the owner through a system's notification card, and the owner's answers. They
   live in the store of the artifact this page is, or in a folder that `systemizer serve` reads for it. A page opened as a plain
   file has neither, and says so. Nothing in an item is ever read as markup. */
const NOTICES = ['alerts', 'approvals'], NOTHING = 'Do Nothing', OWN_WORDS = 'In My Own Words', EVERY = 4000;
const notices = { alerts: null, approvals: null };  // Each page's items as [{ id, v }], null until they are read.
const today = () => new Date().toLocaleDateString('en-CA');
const noticeStore = (async () => {
  const key = $('store-key').textContent.trim();
  if (key) {
    const ask = async (path, body) => {
      const res = await fetch(path, { method: body ? 'POST' : 'GET', headers: { 'X-Systemizer-Key': key }, body: body && JSON.stringify(body), cache: 'no-store' });
      const said = await res.json(); if (!res.ok) throw new Error(said.refused || ''); return said;
    };
    return {
      watch(got, lost) {
        const look = async () => { try { const all = await ask('/notices'); NOTICES.forEach(p => got(p, Object.entries(all[p]).map(([id, v]) => ({ id, v })))); } catch (e) { NOTICES.forEach(lost); } };
        const turn = async () => { if (!document.hidden) await look(); setTimeout(turn, EVERY); };
        turn(); this.look = look;
      },
      async answer(page, d, answer, words) { await ask('/answer', { page, id: d.id, asked: d.v.asked, answer, words }); await this.look(); },
    };
  }
  const db = await dbReady;
  return db && {
    watch(got, lost) { NOTICES.forEach(p => { try { db.collection(p).onSnapshot(snap => got(p, (snap.docs || []).map(d => ({ id: d.id, v: d.data() || {} }))), () => lost(p)); } catch (e) { lost(p); } }); },
    // Only the answer is written, so whatever else an item carries stays as it was.
    answer: (page, d, answer, words) => db.doc(page + '/' + d.id).update(page === 'alerts' ? { answer, words, answered: today() } : { decision: answer, words, decided: today() }),
  };
})();
const isAnswered = (page, v) => page === 'alerts' ? !!v.answer : v.decision === 'approved' || v.decision === 'declined';
const waiting = page => (notices[page] || []).filter(d => !isAnswered(page, d.v)).sort((a, b) => String(a.v.asked || '').localeCompare(String(b.v.asked || '')));
const dayOf = t => { const at = new Date(/^\d{4}-\d{2}-\d{2}$/.test(t) ? t + 'T12:00:00' : t); return isNaN(at) ? '' : at.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }); };
const titleOf = d => String(d.v.problem || d.v.title || d.id);
