import test from 'node:test';
import assert from 'node:assert/strict';
import { loadCore } from './load_core.mjs';
const C = loadCore();
const mem = () => { const m = {}; return { getItem: k => (k in m ? m[k] : null), setItem: (k, v) => { m[k] = String(v); }, removeItem: k => { delete m[k]; } }; };
const bad = { getItem() { throw new Error('x'); }, setItem() { throw new Error('x'); }, removeItem() { throw new Error('x'); } };
const J = o => JSON.parse(JSON.stringify(o));

test('normalizeStudentId', () => {
  assert.equal(C.normalizeStudentId('  3-12 '), '3-12');
  assert.equal(C.normalizeStudentId('   '), null);
  assert.equal(C.normalizeStudentId(''), null);
});
test('resolveSequence', () => {
  const r = C.resolveSequence(['INV-R-02', 'X-9', 'INV-R-01'], [{ id: 'INV-R-01' }, { id: 'INV-R-02' }]);
  assert.deepEqual([...r.items.map(p => p.id)], ['INV-R-02', 'INV-R-01']);
  assert.deepEqual([...r.missing], ['X-9']);
});
test('progress roundtrip and clear', () => {
  const s = mem();
  const p = { student_id: '3-12', seq_index: 1, attempt: 2, phase: 'result', last_grade: { a: 1 } };
  assert.equal(C.saveProgress(s, p), true);
  assert.deepEqual(J(C.loadProgress(s)), p);
  C.clearProgress(s);
  assert.equal(C.loadProgress(s), null);
});
test('throwing storage', () => {
  assert.equal(C.saveProgress(bad, { student_id: 'a' }), false);
  assert.equal(C.loadProgress(bad), null);
  assert.equal(C.appendLocalEvent(bad, {}), false);
  assert.doesNotThrow(() => C.clearProgress(bad));
});
test('corrupt json', () => {
  const s = mem(); s.setItem('hongsu.progress', '{');
  assert.equal(C.loadProgress(s), null);
});
test('resumeTarget', () => {
  const b = { student_id: 'a', seq_index: 2, attempt: 1, last_grade: null };
  assert.equal(C.resumeTarget(null).screen, 'start');
  assert.deepEqual(J(C.resumeTarget({ ...b, phase: 'grading' })), { screen: 'problem', seq_index: 2, attempt: 1 });
  assert.equal(C.resumeTarget({ ...b, phase: 'result', last_grade: {} }).screen, 'result');
  assert.equal(C.resumeTarget({ ...b, phase: 'result' }).screen, 'problem');
  assert.equal(C.resumeTarget({ ...b, phase: 'done' }).screen, 'end');
});
test('progress with custom key leaves default key untouched', () => {
  const s = mem();
  const p = { student_id: 'mock', seq_index: 0, attempt: 1, phase: 'problem', last_grade: null };
  assert.equal(C.saveProgress(s, p, 'hongsu.mock.progress'), true);
  assert.equal(s.getItem('hongsu.progress'), null);
  assert.deepEqual(J(C.loadProgress(s, 'hongsu.mock.progress')), p);
  assert.equal(C.loadProgress(s), null);
  C.saveProgress(s, { student_id: 'real', seq_index: 0, attempt: 1, phase: 'problem' });
  C.clearProgress(s, 'hongsu.mock.progress');
  assert.equal(C.loadProgress(s, 'hongsu.mock.progress'), null);
  assert.equal(C.loadProgress(s).student_id, 'real');
});

test('resumeTarget restores the solution-only screen', () => {
  const g = { answer_id: 'a' };
  assert.deepEqual({ ...C.resumeTarget({ phase: 'solution', seq_index: 1, attempt: 2, last_grade: g }) }, { screen: 'solution', seq_index: 1, attempt: 2 });
  assert.equal(C.resumeTarget({ phase: 'solution', seq_index: 1, attempt: 2, last_grade: null }).screen, 'problem');
  assert.equal(C.resumeTarget({ phase: 'grading', seq_index: 1, attempt: 2, last_grade: null }).screen, 'problem');
});

test('resumeTarget finishing -> pending', () => {
  assert.equal(C.resumeTarget({ phase: 'finishing', seq_index: 8, attempt: 2, last_grade: null }).screen, 'pending');
});

test('resumeTarget restores the hint screen only with a saved grade', () => {
  const g = { answer_id: 'a' };
  assert.deepEqual({ ...C.resumeTarget({ phase: 'hint', seq_index: 3, attempt: 1, last_grade: g }) }, { screen: 'hint', seq_index: 3, attempt: 1 });
  assert.equal(C.resumeTarget({ phase: 'hint', seq_index: 3, attempt: 1, last_grade: null }).screen, 'problem');
  assert.equal(C.resumeTarget({ phase: 'problem', seq_index: 3, attempt: 2, last_grade: null }).screen, 'problem');
});
