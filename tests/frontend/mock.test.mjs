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
  assert.equal(p.success, true); assert.equal(p.problems.length, 11); assert.equal(p.total, 11);
  assert.equal(C.mockResponse('correct', '/results', {}, c).json.success, true);
  assert.equal(C.mockResponse('correct', '/refine', {}, c).json.success, true);
});

test('MOCK_PROBLEMS', () => {
  assert.equal(C.MOCK_PROBLEMS.length, 11);
  const p2 = C.MOCK_PROBLEMS[1];
  assert.equal(p2.id, 'INV-R-02');
  assert.equal(p2.title, '역함수 2번 (난도 중하)');
  assert.equal(p2.correct_answer, '2 (x, y를 교환하지 않고 원래 변수로 옳게 푼 경우도 정답)');
  assert.equal(p2.unit, '역함수'); assert.equal(p2.type, '서술형');
});

test('mock /grade lines carry matched_criterion and a code on wrong lines', () => {
  const r = C.mockResponse('wrong-wrong', '/grade', {}, {}).json;
  assert.ok(r.lines.every(l => Number.isInteger(l.matched_criterion)));
  assert.equal(r.lines[3].code, 'R5');
});
const DEMO = { 'INV-R-04': ['a', 'b', 'c', 'd', 'e', 'f'], 'INV-R-03': ['a', 'b', 'c', 'd', 'e', 'f'] };
test('demo: ocr follows the problem; wrong plan alters exactly one line', () => {
  C.setModelSolutions(DEMO);
  const a1 = C.mockResponse('demo', '/ocr', { problem_id: 'INV-R-03', attempt: 1 }, {}).json.steps.map(s => s.text);
  assert.equal(a1.filter((t, i) => t !== DEMO['INV-R-03'][i]).length, 1);
  const a2 = C.mockResponse('demo', '/ocr', { problem_id: 'INV-R-03', attempt: 2 }, {}).json.steps.map(s => s.text);
  assert.deepEqual(a2, DEMO['INV-R-03']);
  const pass = C.mockResponse('demo', '/ocr', { problem_id: 'INV-R-01', attempt: 1 }, {}).json.steps;
  assert.ok(pass.length >= 1);
  C.setModelSolutions({});
});
test('demo grade plan per problem uses the real main codes', () => {
  const grade = (pid, att, n = 5) => C.mockResponse('demo', '/grade', { problem_id: pid, attempt_count: att,
    solution_steps: Array.from({ length: n }, (_, i) => ({ index: i + 1, text: 't' + i })) }, {}).json;
  const wrongCode = (g) => g.steps.find(s => s.status === 'wrong').code;
  for (const pid of ['INV-R-01', 'INV-R-07', 'INV-R-09', 'INV-R-10']) assert.equal(C.classifyResult(grade(pid, 1)), 'pass', pid);
  const codes = { 'INV-R-04': 'R10', 'INV-R-03': 'R5', 'INV-R-06': 'R3', 'INV-R-05': 'R11', 'INV-R-G1': 'R4' };
  for (const [pid, code] of Object.entries(codes)) {
    assert.equal(C.classifyResult(grade(pid, 1)), 'retry', pid);
    assert.equal(wrongCode(grade(pid, 1)), code, pid);
  }
  assert.equal(C.classifyResult(grade('INV-R-02', 1)), 'retry');
  assert.equal(wrongCode(grade('INV-R-02', 1)), null);
  for (const pid of ['INV-R-04', 'INV-R-03', 'INV-R-05', 'INV-R-G1', 'INV-R-02']) assert.equal(C.classifyResult(grade(pid, 2)), 'pass', pid);
  assert.equal(C.classifyResult(grade('INV-R-06', 2)), 'retry');
});
test('demo INV-R-04: the wrong answer is a real R10 answer and the wrong line carries R10 (12/4 용오 1)', () => {
  C.setModelSolutions(DEMO);
  const ocr = C.mockResponse('demo', '/ocr', { problem_id: 'INV-R-04', attempt: 1 }, {}).json.steps.map(s => s.text);
  assert.deepEqual([...ocr], ['(1) f⁻¹은 f의 역수인 1/f로 읽은 것이다.', '(2) f⁻¹(8) = 1/f(8)', 'f(8) = 3×8 + 2 = 26', '따라서 f⁻¹(8) = 1/26']);
  const g = C.mockResponse('demo', '/grade', { problem_id: 'INV-R-04', attempt_count: 1, solution_steps: ocr.map((t, i) => ({ index: i + 1, text: t })) }, {}).json;
  const w = g.steps.filter(s => s.status === 'wrong');
  assert.equal(w.length, 1);
  assert.equal(w[0].text, '(1) f⁻¹은 f의 역수인 1/f로 읽은 것이다.');
  assert.equal(w[0].code, 'R10');
  const ocr2 = C.mockResponse('demo', '/ocr', { problem_id: 'INV-R-04', attempt: 2 }, {}).json.steps.map(s => s.text);
  assert.deepEqual(ocr2, DEMO['INV-R-04']);
  C.setModelSolutions({});
});
test('INV-R-G1 has four figures and the statement/answer from the lesson plan', () => {
  const g1 = C.MOCK_PROBLEMS.find(p => p.id === 'INV-R-G1');
  assert.deepEqual([...g1.figures.map(f => f.label)], ['ㄱ', 'ㄴ', 'ㄷ', 'ㄹ']);
  assert.ok(g1.figures.every(f => /^M[\d\s.LCQ]+$/.test(f.path)));
  assert.equal(g1.correct_answer, 'ㄱ, ㄹ');   // 12/5: 교과서 그림으로 바뀌어 정답 ㄱ, ㄹ
  assert.match(g1.statement, /^아래 네 함수의 그래프 ㄱ~ㄹ 가운데 역함수가 존재하는 것을 모두 고르고/);
  assert.match(g1.statement, /\(각 함수의 공역은 치역과 같다\.\)$/);
  assert.equal(g1.figure_source, '동아출판 공통수학2 108쪽');
  assert.deepEqual([...g1.figures.map(f => f.src)], ['a', 'b', 'c', 'd'].map(c => '/static/figures/INV-R-G1_tb_' + c + '.png'));
});
test('demo ocr for G1 uses the lesson-plan lines', () => {
  C.setModelSolutions({});
  const l = C.mockResponse('demo', '/ocr', { problem_id: 'INV-R-G1', attempt: 2 }, {}).json.steps.map(s => s.text);
  assert.equal(l.length, 5);
  assert.equal(l[4], '따라서 ㄱ, ㄷ');
});
