import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadCore } from './load_core.mjs';

const dir = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'hongsu', 'static');
const read = (f) => readFileSync(join(dir, f), 'utf8');
const core = loadCore();

test('question_by_code.json: 22 sentences from 붙임 1 (R1~R11 x q1/q2), with a _comment', () => {
  const q = JSON.parse(read('question_by_code.json'));
  assert.match(q._comment, /붙임 1/);
  const codes = Object.keys(q).filter(k => !k.startsWith('_'));
  assert.deepEqual(codes, Array.from({ length: 11 }, (_, i) => 'R' + (i + 1)));
  for (const c of codes) { assert.ok(q[c].q1.length > 5, c); assert.ok(q[c].q2.length > 5, c); }
  assert.match(q.R8.q1, /^f⁻¹\(a\)=b는 f\(b\)=a와 같은 말입니다/);   // 붙임 1 원문(12/1·12/5 수업안 hwp·pdf)은 a
  assert.match(q.R10.q2, /f\(a\)=8이 되는 a를 구해 보세요/);
});
test('model_solutions.json covers the lesson sequence and never leaks codes', () => {
  const raw = read('model_solutions.json');
  assert.ok(!/\bR\d+\b|\bJ\d\b/.test(raw));
  const m = JSON.parse(raw);
  for (const id of core.CONFIG.LESSON_SEQUENCE) assert.ok(Array.isArray(m[id]) && m[id].length > 0, id);
  assert.equal('INV-R-08' in m, false);
  assert.equal(m['INV-R-G1'].length, 5);
});
