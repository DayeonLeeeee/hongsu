import test from 'node:test';
import assert from 'node:assert/strict';
import { loadCore } from './load_core.mjs';
const C = loadCore();
const J = o => JSON.parse(JSON.stringify(o));

test('makeEvent', () => {
  const ev = C.makeEvent('grade_shown', { student_id: '3-12', problem_id: 'INV-R-02', attempt: 1, answer_id: 'A-1' }, '2026-12-01T00:00:00Z');
  assert.deepEqual(J(ev), { student_id: '3-12', problem_id: 'INV-R-02', attempt: 1, event: 'grade_shown', answer_id: 'A-1', ts: '2026-12-01T00:00:00Z', client: 'student.html@field-1' });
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
  assert.equal(C.appendLocalEvent(s, { event: 'm' }, 'hongsu.mock.events'), true);
  assert.equal(s.getItem('hongsu.events'), null);
  assert.deepEqual(J(C.readLocalEvents(s, 'hongsu.mock.events')).map(e => e.event), ['m']);
  assert.deepEqual(J(C.readLocalEvents(s)), []);
});
