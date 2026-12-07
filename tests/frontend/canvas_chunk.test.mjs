import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadCore } from './load_core.mjs';

const C = loadCore();
const LIMIT = 40000;
const pts = n => Array.from({ length: n * 2 }, (_, i) => (i * 37) % 1600);
const stroke = (t, n) => ({ t, action: 'stroke', tool: 'pen', pts: pts(n) });
const J = x => JSON.parse(JSON.stringify(x));
const bytes = chunk => JSON.stringify(chunk).length;

test('short log stays in one chunk', () => {
  const log = [stroke(1, 20), stroke(2, 20)];
  const ch = J(C.chunkCanvasLog(log, LIMIT));
  assert.equal(ch.length, 1);
  assert.deepEqual(ch[0], log);
});
test('long log is split in order, every chunk under the limit, nothing lost', () => {
  const log = Array.from({ length: 300 }, (_, i) => stroke(i, 60));
  assert.ok(bytes(log) > 100000);
  const ch = J(C.chunkCanvasLog(log, LIMIT));
  assert.ok(ch.length > 1);
  ch.forEach(c => assert.ok(bytes(c) < LIMIT));
  assert.deepEqual(ch.flat().map(e => e.t), log.map(e => e.t));
});
test('one oversized entry (clear) is thinned, not dropped', () => {
  const big = { t: 9, action: 'clear', removed: Array.from({ length: 200 }, () => ({ tool: 'pen', pts: pts(300) })) };
  assert.ok(bytes(big) > LIMIT);
  const ch = J(C.chunkCanvasLog([stroke(1, 10), big], LIMIT));
  ch.forEach(c => assert.ok(bytes(c) < LIMIT));
  const e = ch.flat().find(x => x.action === 'clear');
  assert.equal(e.thinned, true);
  assert.equal(e.removed.length, 200);
});
test('empty log gives no chunk', () => {
  assert.deepEqual(J(C.chunkCanvasLog([], LIMIT)), []);
});
