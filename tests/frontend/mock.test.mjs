import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadCore } from './load_core.mjs';

const C = loadCore();
const run = (sc, n) => {
  const counters = { grade: 0 }, out = [];
  for (let i = 0; i < n; i++) {
    const r = C.mockResponse(sc, '/grade', { problem_id: 'INV-R-02' }, counters);
    out.push(r);
  }
  return out;
};
const kinds = (sc, n) => run(sc, n).map(r => C.classifyResult(JSON.parse(JSON.stringify(r.json))));

test('scenario sequences', () => {
  assert.deepEqual(kinds('correct', 1), ['pass']);
  assert.deepEqual(kinds('correct-but-wrong-line', 2), ['retry', 'pass']);
  assert.deepEqual(kinds('wrong-correct', 2), ['retry', 'pass']);
  assert.deepEqual(kinds('wrong-wrong', 2), ['retry', 'retry']);
  assert.deepEqual(kinds('review', 2), ['retry', 'pass']);
  assert.deepEqual(kinds('incomplete', 2), ['retry', 'pass']);
});

test('scenario details', () => {
  const a = run('correct-but-wrong-line', 1)[0].json;
  assert.equal(a.math_result_correct, true);
  assert.ok(a.steps.some(s => s.status === 'wrong'));
  const r = run('review', 1)[0].json;
  assert.equal(r.review_needed, true);
  assert.equal(r.math_result_correct, null);
  assert.equal(run('incomplete', 1)[0].json.response_complete, false);
});

test('fail-once', () => {
  const rs = run('fail-once', 3);
  assert.equal(rs[0].status, 502);
  assert.deepEqual({ ...rs[0].json }, { success: false, error: 'mock: 채점 서버 응답 없음' });
  assert.equal(C.classifyResult(JSON.parse(JSON.stringify(rs[1].json))), 'retry');
  assert.equal(C.classifyResult(JSON.parse(JSON.stringify(rs[2].json))), 'pass');
});

test('grade response has server fields', () => {
  const g = run('wrong-wrong', 1)[0];
  assert.equal(g.status, 200);
  for (const k of ['success', 'answer_id', 'input_status', 'lines', 'main_error_code', 'justification_level',
    'math_result_correct', 'review_needed', 'review_reason', 'response_complete', 'missing_criteria',
    'is_correct', 'steps', 'reveal_answer', 'feedback']) assert.ok(k in g.json, k);
  assert.deepEqual(JSON.parse(JSON.stringify(g.json.feedback)), { feedback: '', detailed_feedback: '', next_focus: [] });
  assert.equal(g.json.steps.length, 6);
  const s4 = g.json.steps[3];
  assert.equal(s4.status, 'wrong'); assert.ok(s4.code); assert.ok(s4.explanation);
  assert.equal(g.json.steps[4].depends_on_line_id, 4);
  for (const k of ['index', 'text', 'status', 'explanation', 'depends_on_line_id', 'code', 'quote']) assert.ok(k in s4, k);
});

test('other paths', () => {
  const c = { grade: 0 };
  const ms = C.mockResponse('correct', '/master_solution', {}, c);
  assert.equal(ms.status, 404);
  assert.deepEqual({ ...ms.json }, { success: false, error: '모범답안이 등록되지 않았습니다' });
  assert.equal(C.mockResponse('correct', '/lesson_events', {}, c).status, 404);
  const o = C.mockResponse('correct', '/ocr', {}, c).json;
  assert.equal(o.success, true); assert.equal(o.steps.length, 6);
  assert.deepEqual({ ...o.steps[0] }, { index: 1, text: 'y=ax+3에서 x와 y를 바꾸면 x=ay+3' });
  const p = C.mockResponse('correct', '/admin/problems', {}, c).json;
  assert.equal(p.success, true); assert.equal(p.problems.length, 10); assert.equal(p.total, 10);
  assert.equal(C.mockResponse('correct', '/results', {}, c).json.success, true);
  assert.equal(C.mockResponse('correct', '/refine', {}, c).json.success, true);
});

test('MOCK_PROBLEMS', () => {
  assert.equal(C.MOCK_PROBLEMS.length, 10);
  const p2 = C.MOCK_PROBLEMS[1];
  assert.equal(p2.id, 'INV-R-02');
  assert.equal(p2.title, '역함수 2번 (난도 중하)');
  assert.equal(p2.correct_answer, '2 (x, y를 교환하지 않고 원래 변수로 옳게 푼 경우도 정답)');
  assert.equal(p2.unit, '역함수'); assert.equal(p2.type, '서술형');
});
