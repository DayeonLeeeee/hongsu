import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadCore } from './load_core.mjs';

const core = loadCore();
const base = { success: true, input_status: 'confirmed', math_result_correct: true,
  main_error_code: null, review_needed: false, response_complete: true,
  steps: [{ status: 'ok', text: 'x' }] };
const g = (o) => ({ ...base, ...o });

test('pass', () => assert.equal(core.classifyResult(g({})), 'pass'));
test('retry cases', () => {
  const cases = [
    g({ steps: [{ status: 'ok' }, { status: 'wrong' }] }),
    g({ main_error_code: 'R5' }),
    g({ math_result_correct: false }),
    g({ math_result_correct: null, review_needed: true }),
    g({ response_complete: false }),
  ];
  for (const c of cases) assert.equal(core.classifyResult(c), 'retry');
});
test('rewrite cases', () => {
  assert.equal(core.classifyResult(g({ input_status: 'not_attempted' })), 'rewrite');
  assert.equal(core.classifyResult(g({ input_status: 'unreadable' })), 'rewrite');
});
test('afterResult', () => {
  assert.equal(core.afterResult('pass', 1), 'next');
  assert.equal(core.afterResult('retry', 1), 'retry');
  assert.equal(core.afterResult('retry', 2), 'next');
  assert.equal(core.afterResult('rewrite', 1), 'rewrite');
  assert.equal(core.afterResult('rewrite', 2), 'rewrite');
});
test('canShowSolution', () => {
  assert.equal(core.canShowSolution('pass', 1), true);
  assert.equal(core.canShowSolution('retry', 1), false);
  assert.equal(core.canShowSolution('retry', 2), true);
  assert.equal(core.canShowSolution('pass', 2), true);
  assert.equal(core.canShowSolution('rewrite', 1), false);
});

test('missing/null response_complete still passes', () => {
  const u = g({}); delete u.response_complete;
  assert.equal(core.classifyResult(u), 'pass');
  assert.equal(core.classifyResult(g({ response_complete: null })), 'pass');
  assert.equal(core.classifyResult(g({ response_complete: false })), 'retry');
});
