import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadCore } from './load_core.mjs';

const dir = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'hongsu', 'static');
const read = (f) => readFileSync(join(dir, f), 'utf8');
const core = loadCore();

test('question_by_code.json: only the professor example for R5, with a _comment', () => {
  const q = JSON.parse(read('question_by_code.json'));
  assert.match(q._comment, /오세준/);
  assert.deepEqual(Object.keys(q).filter(k => !k.startsWith('_')), ['R5']);
  assert.match(q.R5, /부호가 어떻게 되는지/);
});
test('model_solutions.json covers the lesson sequence and never leaks codes', () => {
  const raw = read('model_solutions.json');
  assert.ok(!/\bR\d+\b|\bJ\d\b/.test(raw));
  const m = JSON.parse(raw);
  for (const id of core.CONFIG.LESSON_SEQUENCE) assert.ok(Array.isArray(m[id]) && m[id].length > 0, id);
});
