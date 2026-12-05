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
    g({ math_result_correct: false }),   // 틀린 줄이 없어도 최종 답이 틀렸으면 통과가 아니다(11/26)
    g({ response_complete: false }),
    g({ steps: [] }),
    g({ steps: [{ status: 'unclear' }] }),
  ];
  for (const c of cases) assert.equal(core.classifyResult(c), 'retry');
});
test('review_needed alone (e.g. J) does not force a retry: answer and wrong lines decide (12/4)', () => {
  assert.equal(core.classifyResult(g({ review_needed: true, review_reason: 'J1·J2 경계' })), 'pass');
  assert.equal(core.classifyResult(g({ review_needed: true, steps: [{ status: 'wrong' }] })), 'retry');
  assert.equal(core.classifyResult(g({ review_needed: true, math_result_correct: false })), 'retry');
});
test('resultStatus separates ordinary retry from 미완·기권 for the record', () => {
  assert.equal(core.resultStatus(g({})), 'pass');
  assert.equal(core.resultStatus(g({ review_needed: true })), 'pass');
  assert.equal(core.resultStatus(g({ steps: [{ status: 'wrong' }] })), 'retry');
  assert.equal(core.resultStatus(g({ math_result_correct: null, response_complete: false })), 'incomplete');
  assert.equal(core.resultStatus(g({ math_result_correct: null, steps: [{ status: 'unclear' }] })), 'abstain');   // 12/5: 기권은 읽을 수 있는 줄이 없을 때
  assert.equal(core.resultStatus(g({ input_status: 'unreadable' })), 'rewrite');
});
test('12/5: 틀린 줄이 없고 끝까지 썼으면 코드·검토 요청과 상관없이 통과 화면(⑤), 정오는 math_result_correct로', () => {
  for (const o of [{ main_error_code: 'R5' }, { math_result_correct: null, review_needed: true }, { review_needed: true, review_sources: ['model'] }])
    assert.equal(core.classifyResult(g(o)), 'pass');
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
test('canShowSolution is always false when ENABLE_SOLUTION=false (default)', () => {
  assert.equal(core.CONFIG.ENABLE_SOLUTION, false);
  for (const k of ['pass', 'retry', 'rewrite']) for (const a of [1, 2]) assert.equal(core.canShowSolution(k, a), false);
});
test('afterGradeStep follows AFTER_SECOND only after a graded final attempt', () => {
  assert.equal(core.CONFIG.AFTER_SECOND, 'next');
  const c = (m) => ({ AFTER_SECOND: m, MAX_ATTEMPTS: 2 });
  assert.equal(core.afterGradeStep('retry', 2), 'next');
  assert.equal(core.afterGradeStep('pass', 2), 'next');
  assert.equal(core.afterGradeStep('retry', 2, c('result')), 'result');
  assert.equal(core.afterGradeStep('retry', 2, c('solution')), 'solution');
  assert.equal(core.afterGradeStep('pass', 2, c('solution')), 'solution');
  assert.equal(core.afterGradeStep('pass', 2, c('bogus')), 'result');
  for (const m of ['next', 'result', 'solution']) {
    assert.equal(core.afterGradeStep('pass', 1, c(m)), 'result');
    assert.equal(core.afterGradeStep('retry', 1, c(m)), 'result');
    assert.equal(core.afterGradeStep('rewrite', 2, c(m)), 'result');
  }
});
test('canShowSolution (ENABLE_SOLUTION=true)', () => {
  core.CONFIG.ENABLE_SOLUTION = true;
  try {
  assert.equal(core.canShowSolution('pass', 1), true);
  assert.equal(core.canShowSolution('retry', 1), false);
  assert.equal(core.canShowSolution('retry', 2), true);
  assert.equal(core.canShowSolution('pass', 2), true);
  assert.equal(core.canShowSolution('rewrite', 1), false);
  } finally { core.CONFIG.ENABLE_SOLUTION = false; }
});

test('missing/null response_complete still passes', () => {
  const u = g({}); delete u.response_complete;
  assert.equal(core.classifyResult(u), 'pass');
  assert.equal(core.classifyResult(g({ response_complete: null })), 'pass');
  assert.equal(core.classifyResult(g({ response_complete: false })), 'retry');
});
