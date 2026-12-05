import test from 'node:test';
import assert from 'node:assert/strict';
import { loadCore } from './load_core.mjs';
const C = loadCore();
const J = o => JSON.parse(JSON.stringify(o));

test('makeEvent', () => {
  const ev = C.makeEvent('grade_shown', { student_id: '3-12', problem_id: 'INV-R-02', attempt: 1, answer_id: 'A-1', event_id: 'e1' }, '2026-12-01T00:00:00Z');
  assert.deepEqual(J(ev), { student_id: '3-12', problem_id: 'INV-R-02', attempt: 1, event: 'grade_shown', answer_id: 'A-1', ts: '2026-12-01T00:00:00Z', client: 'student.html@field-1', event_id: 'e1' });
  // 번호를 주지 않으면 기록마다 새 번호 (서버가 같은 번호를 한 번만 넣는다)
  const a = C.makeEvent('x', {}, 't'), b = C.makeEvent('x', {}, 't');
  assert.ok(a.event_id && b.event_id && a.event_id !== b.event_id);
});
test('makeEvent extra fields never override base fields', () => {
  const ev = C.makeEvent('lines_edited', { student_id: 's', attempt: 1, extra: { ocr_original: ['a'], submitted: ['b'], added: 0, deleted: 0, edited: 1, event: 'x' } }, 't');
  assert.deepEqual(J(ev.ocr_original), ['a']);
  assert.equal(ev.edited, 1);
  assert.equal(ev.event, 'lines_edited');
});
test('summarizeEdits', () => {
  const orig = ['a', 'b', 'c', 'd'];
  const same = C.summarizeEdits(orig, orig.map(t => ({ orig: t, text: t })));
  assert.equal(same.changed, false);
  assert.deepEqual(J(same.steps), [1, 2, 3, 4].map((i, k) => ({ index: i, text: orig[k] })));
  const r = C.summarizeEdits(orig, [{ orig: 'a', text: 'a' }, { orig: 'b', text: 'B ' }, { orig: 'd', text: 'd' },
    { orig: null, text: ' new ' }, { orig: null, text: '   ' }]);
  assert.deepEqual(J(r.submitted), ['a', 'B', 'd', 'new']);
  assert.deepEqual(J(r.steps.map(s => s.index)), [1, 2, 3, 4]);
  assert.deepEqual([r.added, r.deleted, r.edited, r.changed], [1, 1, 1, true]);
  assert.deepEqual(J(r.ocr_original), orig);
  const emptied = C.summarizeEdits(['a'], [{ orig: 'a', text: '' }]);
  assert.deepEqual([emptied.steps.length, emptied.deleted, emptied.edited], [0, 1, 0]);
});
test('local events append/read', () => {
  const m = {};
  const s = { getItem: k => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = v; }, removeItem: k => { delete m[k]; } };
  assert.deepEqual(J(C.readLocalEvents(s)), []);
  assert.equal(C.appendLocalEvent(s, { event: 'a' }), true);
  assert.equal(C.appendLocalEvent(s, { event: 'b' }), true);
  assert.deepEqual(J(C.readLocalEvents(s)).map(e => e.event), ['a', 'b']);
});
test('postEvent', async () => {
  let call;
  assert.equal(await C.postEvent(async (u, o) => { call = [u, o]; return { ok: true, status: 200 }; }, '/e', { a: 1 }), 'sent');
  assert.equal(call[0], '/e');
  assert.equal(call[1].method, 'POST');
  assert.equal(call[1].headers['Content-Type'], 'application/json');
  assert.equal(call[1].body, '{"a":1}');
  assert.equal(await C.postEvent(async () => ({ ok: false, status: 404 }), '/e', {}), 'skipped');
  assert.equal(await C.postEvent(async () => { throw new Error('net'); }, '/e', {}), 'skipped');
  assert.equal(await C.postEvent(() => { throw new Error('sync'); }, '/e', {}), 'skipped');
});
test('local events with custom key leave default key untouched', () => {
  const m = {};
  const s = { getItem: k => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = v; }, removeItem: k => { delete m[k]; } };
  assert.equal(C.appendLocalEvent(s, { event: 'm' }, 'hongsu.test.events'), true);
  assert.equal(s.getItem('hongsu.events'), null);
  assert.deepEqual(J(C.readLocalEvents(s, 'hongsu.test.events')).map(e => e.event), ['m']);
  assert.deepEqual(J(C.readLocalEvents(s)), []);
});

// ── 12/5 보낼 기록 보관함 ──
function mem(limit) {
  const m = {};
  return { m, getItem: k => (k in m ? m[k] : null), removeItem: k => { delete m[k]; },
    setItem: (k, v) => { const size = Object.entries(m).reduce((n, [kk, vv]) => n + (kk === k ? 0 : vv.length), 0) + v.length;
      if (limit && size > limit) { const e = new Error('QuotaExceededError'); e.name = 'QuotaExceededError'; throw e; } m[k] = v; } };
}
test('outbox keeps events until the server says saved', () => {
  const s = mem();
  C.outboxAdd(s, { event_id: 'a', event: 'hint_used' });
  C.outboxAdd(s, { event_id: 'b', event: 'problem_done' });
  C.outboxAdd(s, { event_id: 'c', event: 'bad' });
  const done = C.outboxDone({ results: [{ event_id: 'a', saved: true }, { event_id: 'b', saved: false }, { event_id: 'c', saved: false, rejected: 'event: ...' }] });
  assert.deepEqual(J(done), ['a', 'c']);
  C.outboxRemove(s, done);
  assert.deepEqual(J(C.outboxRead(s)).map(e => e.event_id), ['b']);   // 저장 안 된 것은 남는다
  assert.deepEqual(J(C.outboxDone(null)), []);                         // 응답이 없으면 아무것도 지우지 않는다
  assert.deepEqual(J(C.outboxDone({ success: false })), []);
});
test('outbox makes room by trimming the local copy, never the outbox', () => {
  const s = mem(2500);
  for (let i = 0; i < 20; i++) C.appendLocalEvent(s, { event: 'old', pad: 'x'.repeat(80) });
  let ok = true;
  for (let i = 0; i < 12 && ok; i++) ok = C.outboxAdd(s, { event_id: 'e' + i, pad: 'y'.repeat(80) });
  assert.equal(ok, true);
  assert.equal(C.outboxRead(s).length, 12);
  assert.ok(C.readLocalEvents(s).length < 20);
});
test('retry delay grows to 1 minute and permanent errors are only 4xx except 408/429', () => {
  assert.equal(C.retryDelay(0), 2000);
  assert.equal(C.retryDelay(100), 60000);
  assert.deepEqual([400, 404, 413, 408, 429, 500, 502, 0].map(C.isPermanentHttpError), [true, true, true, false, false, false, false, false]);
});
