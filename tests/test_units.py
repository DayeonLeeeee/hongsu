# coding: utf-8
"""단위 테스트: 채점 검증(validate), 유틸, 코드북 조회, 프롬프트 고정, 회귀 테스트 비교 (LLM 호출 없음).

실행: 저장소 루트에서  python -m pytest tests -q
"""
import hashlib
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "experiments"))

import rv2_codebook  # noqa: E402
import rv2_grader as g  # noqa: E402
from hongsu import utils  # noqa: E402
from prompts import rv2 as p_rv2  # noqa: E402
from tests.test_rv2_sanitize import ANSWER, PID, good  # noqa: E402

# 채점 검증 validate(): 키트 run_eval.validate()와 같은 기계 검증


def test_validate_passes_clean_result():
    assert g.validate(good(), ANSWER, ["R8"], True, [1, 2, 3, 4, 5]) == []


def test_validate_rejects_quote_not_in_answer():
    """환각 차단: wrong 줄의 인용이 학생 답안에 없으면 검수 사유."""
    p = good()
    p["lines"][1]["quote"] = "f(3)=7"
    assert any("quote가 답안 원문에 없음" in i for i in g.validate(p, ANSWER, ["R8"], True))


def test_validate_quote_ignores_whitespace_only():
    p = good()
    p["lines"][1]["quote"] = "f^(-1) (a) = 2"
    assert g.validate(p, ANSWER, ["R8"], True) == []


def test_validate_wrong_line_needs_quote():
    p = good()
    p["lines"][1]["quote"] = None
    assert any("quote 없음" in i for i in g.validate(p, ANSWER, ["R8"], True))


def test_validate_rejects_code_outside_problem():
    p = good()
    p["lines"][1]["code"] = "R5"
    p["main_error_code"] = "R5"
    issues = g.validate(p, ANSWER, ["R8"], True)
    assert any("허용 밖 코드 R5" in i for i in issues) and any("main_error_code 허용 밖" in i for i in issues)


def test_validate_grade_only_skips_code_check():
    p = good()
    p["lines"][1]["code"] = "R5"
    p["main_error_code"] = "R5"
    assert g.validate(p, ANSWER, [], False) == []


def test_validate_missing_criteria_must_be_criterion_numbers():
    p = good()
    p["missing_criteria"] = [3, 9]
    issues = g.validate(p, ANSWER, ["R8"], True, [1, 2, 3, 4, 5])
    assert len(issues) == 1 and "[9]" in issues[0]


# 유틸


@pytest.mark.parametrize("v,want", [
    (5, 5), ("5", 5), ("⑤", 5), ("기준5", 5), (3.0, 3), ("3.0", 3),
    (3.5, None), ("2.5", None), (True, None), (None, None), ("", None), ("없음", None),
])
def test_to_int(v, want):
    assert g._to_int(v) == want


def test_steps_to_answer_text_numbers_lines_and_skips_blank():
    steps = [{"index": 1, "text": " f(1)=3 "}, {"index": 2, "text": ""}, {"index": 3, "text": "답 5"}]
    assert g.steps_to_answer_text(steps) == "1) f(1)=3\n3) 답 5"
    assert g.steps_to_answer_text([{"text": "a"}, {"text": "b"}]) == "1) a\n2) b"


def test_to_server_steps_keeps_front_fields():
    p = good()
    p["lines"][1]["depends_on"] = [1, 2]
    steps = g.to_server_steps(p)
    assert [s["index"] for s in steps] == [1, 2]
    assert steps[1]["status"] == "wrong" and steps[1]["code"] == "R8" and steps[1]["depends_on_line_id"] == 1
    assert g.to_server_steps(None) == []


def test_normalize_plain_latex():
    assert utils.normalize_plain(r"$f^{-1}(x)=\frac{x-2}{3}$") == "f^-1(x)=((x-2)/3)"   # x−2/3이 되면 안 됨
    assert utils.normalize_plain(r"\frac{1}{2} + \frac{a+b}{c-1}") == "(1/2) + ((a+b)/(c-1))"
    assert utils.normalize_plain(r"\sqrt{x} \leq 2 \times \pi") == "√x ≤ 2 × π"
    assert utils.normalize_plain(r"\sqrt{x+1}") == "√(x+1)"   # √x+1이 되면 안 됨
    assert utils.normalize_plain("") == ""


def test_parse_tool_use_reads_tool_or_text_and_raises_on_nothing():
    from types import SimpleNamespace as NS
    assert utils.parse_tool_use(NS(content=[NS(type="tool_use", input={"a": 1})])) == {"a": 1}
    assert utils.parse_tool_use(NS(content=[NS(type="text", text='결과: {"a": 2}')])) == {"a": 2}
    with pytest.raises(ValueError):
        utils.parse_tool_use(NS(content=[NS(type="text", text="없음")]))


def test_make_image_block():
    b = utils.make_image_block("QUJD", "image/png")
    assert b == {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"}}


# 코드북, 프롬프트


def test_codebook_lookups():
    assert rv2_codebook.has_problem(PID) and not rv2_codebook.has_problem("NOPE")
    assert rv2_codebook.allowed_codes(PID) == ["R8"]
    assert [int(r["line_no"]) for r in rv2_codebook.lines_for(PID)] == [1, 2, 3, 4, 5]
    with pytest.raises(KeyError):
        rv2_codebook.problem("NOPE")


def test_every_problem_builds_a_prompt_with_its_codes():
    mats = rv2_codebook.get()
    for pr in mats["problems"]:
        b = p_rv2.build_prompt(mats, pr["problem_id"])
        assert "{STUDENT_ANSWER}" in b["user_template"]
        assert b["allowed_codes"] and all(c in b["system"] + b["user_template"] for c in b["allowed_codes"])


# 프롬프트 지문. 프롬프트 바꾸면 깨짐 -> PORT_VERSION 올리고 새 지문 적기
# (안 올리면 결과 파일에서 두 프롬프트를 구분 못 함)
PROMPT_FINGERPRINT = {
    "R-v3-with_codebook-kit-1.2-20261022-hongsu-rv2-1.3-xdfcadb76": "a843fc32e2382099",
    "R-v3-with_codebook-kit-1.2-20261022-hongsu-rv2-1.4-xdfcadb76": "7a1d2b54929654b9",  # 1.4: error_criterion 칸
    "R-v3-with_codebook-kit-1.2-20261022-hongsu-rv2-1.5-xdfcadb76": "877183f70c90d0ec",  # 1.5: stopped_midway 칸
    "R-v3-with_codebook-kit-1.2-20261022-hongsu-rv2-1.6-xdfcadb76": "edf92c57f143a7fb",  # 1.6: 1.3 + violated_criterion (stopped_midway 없음)
    "R-v3-with_codebook-kit-1.2-20261022-hongsu-rv2-1.7-xdfcadb76": "edf92c57f143a7fb",  # 1.7: dataset_rv2로는 1.6과 같은 문구 (R-v3.1 자료 지원만 추가)
    "R-v3-with_codebook-kit-1.2-20261022-hongsu-rv2-1.8-xdfcadb76": "8144a76338e50d94",  # 1.8
    "R-v3-with_codebook-kit-1.2-20261022-hongsu-rv2-1.9-xdfcadb76": "c3c2c24628b988a0",  # 1.9: justification_reason 칸
    "R-v3-with_codebook-kit-1.2-20261022-hongsu-rv2-1.10-xdfcadb76": "2f318f687cd13797",  # 1.10
    "R-v3-with_codebook-kit-1.2-20261022-hongsu-rv2-1.11-xdfcadb76": "45a861bc78e95cfb",  # 1.11
    "R-v3-with_codebook-kit-1.2-20261022-hongsu-rv2-1.10-xdfcadb76-s1662b906": "db0f45eef73a075f",  # 1.10 + 문항지 발문
    "R-v3-with_codebook-kit-1.2-20261022-hongsu-rv2-1.12-xdfcadb76": "e3f2f26f86aa70ea",
    "R-v3.2-with_codebook-kit-1.2-20261022-hongsu-rv2-1.14-xdfcadb76-s2fb9b7e6": "b93711e55d735902",  # 1.12: 12/4 확인요청 회신 (R5 제외, INV-R-03 정답 주석, J 규칙 3 예외)
}


def _prompt_fingerprint():
    mats = rv2_codebook.get()
    added = set((mats.get("additions") or {}).get("problems", []))   # 현장 추가 문항(INV-R-G1)은 엑셀 문항 지문에서 뺀다
    h = hashlib.sha256()
    for pr in mats["problems"]:
        if pr["problem_id"] in added:
            continue
        for mode in ("with_codebook", "grade_only"):
            b = p_rv2.build_prompt(mats, pr["problem_id"], mode)
            schema = json.dumps(p_rv2.tool_schema(mode), ensure_ascii=False, sort_keys=True)
            h.update((b["system"] + "\x00" + b["user_template"] + "\x00" + schema).encode())
    return p_rv2.build_prompt(mats, PID)["version"], h.hexdigest()[:16]


def test_prompt_change_requires_version_bump():
    version, fp = _prompt_fingerprint()
    assert version in PROMPT_FINGERPRINT, (
        f"새 프롬프트 버전 {version}: tests/test_units.py PROMPT_FINGERPRINT에 \"{version}\": \"{fp}\" 추가")
    assert PROMPT_FINGERPRINT[version] == fp, (
        f"프롬프트 내용이 바뀌었는데 버전({version})은 그대로다. prompts/rv2.py PORT_VERSION을 올릴 것 (새 지문 {fp})")


# 회귀 테스트(실험 3-3) 비교


def _rec(aid, code="R8", first=2, outcome="graded"):
    lines = [{"no": 1, "judgment": "wrong", "matched_criterion": first}] if first else []
    return {"answer_id": aid, "outcome": outcome, "prompt_version": "v", "grader_version": "g", "model": "m",
            "result": {"main_error_code": code, "justification_level": "J1", "response_complete": True,
                       "lines": lines}}


def _write(path, recs):
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n", encoding="utf-8")
    return str(path)


def test_regression_set_is_20_dev_answers_covering_every_problem():
    import regression as R
    assert len(R.REGRESSION_IDS) == 20 and len(set(R.REGRESSION_IDS)) == 20
    assert all(i.startswith("A-") for i in R.REGRESSION_IDS)          # holdout(H-) 금지
    assert {i[:4] for i in R.REGRESSION_IDS} == {f"A-{n:02d}" for n in range(1, 11)}
    assert [r["answer_id"] for r in R.load_rows()] == R.REGRESSION_IDS


def test_regression_compare_flags_only_changed_fields(tmp_path):
    import regression as R
    ids = ["A-01-A", "A-01-C", "A-02-A"]
    base = _write(tmp_path / "b.jsonl", [_rec("A-01-A"), _rec("A-01-C", None, None), _rec("A-02-A", "R6", 3)])
    run = _write(tmp_path / "r.jsonl", [_rec("A-01-A"), _rec("A-01-C", None, None), _rec("A-02-A", "R6", 4)])
    cmp = R.compare(run, base, ids)
    assert cmp["changed"] == ["A-02-A"] and cmp["missing"] == []
    assert "| A-02-A | first_error | 3 | 4 |" in cmp["table"]
    assert "바뀐 답안: 1/3" in R.report(cmp, run, len(ids))


def test_regression_main_returns_nonzero_on_change_and_saves_baseline(tmp_path, monkeypatch):
    import regression as R
    monkeypatch.setattr(R, "REG_DIR", str(tmp_path))
    run = _write(tmp_path / "r.jsonl", [_rec(i) for i in R.REGRESSION_IDS])
    base = str(tmp_path / "baseline.jsonl")
    assert R.main(["--compare", run, "--save-baseline", "--baseline", base]) == 0 and os.path.exists(base)
    assert R.main(["--compare", run, "--baseline", base]) == 0
    changed = _write(tmp_path / "r2.jsonl", [_rec(i, outcome="review") for i in R.REGRESSION_IDS])
    assert R.main(["--compare", changed, "--baseline", base]) == 1


# 비용


def test_call_cost_uses_model_price_and_date_suffix():
    import usage_cost as U
    u = {"input_tokens": 1_000_000, "output_tokens": 100_000, "cache_read_input_tokens": 1_000_000}
    assert U.call_cost("claude-opus-5-5", u) == pytest.approx(4 + 2 + 0.2)
    assert U.call_cost("claude-haiku-4-5-20251001", {"input_tokens": 2000, "output_tokens": 1000}) == pytest.approx(0.007)
    assert U.call_cost("unknown-model", u) is None and U.call_cost("claude-opus-5-5", None) is None


def test_record_cost_sums_calls_by_responding_model():
    import usage_cost as U
    rec = {"model": "claude-opus-5-5", "n_calls": 2, "raw_responses": [
        {"model": "claude-opus-5-5", "usage": {"input_tokens": 5000, "output_tokens": 1000}},
        {"model": "claude-opus-4-6", "usage": {"input_tokens": 5000, "output_tokens": 1000}}]}
    assert U.record_cost(rec) == pytest.approx(0.02 + 0.02 + 0.025 + 0.025)
    assert U.record_cost({"n_calls": 0, "raw_responses": []}) == 0.0
    rec["raw_responses"][1]["model"] = "mystery"
    assert U.record_cost(rec) is None          # 가격 모르는 호출이 있으면 추정하지 않음


def test_diagnose_records_cost():
    from tests.test_rv2_sanitize import FakeClient, _tool_block
    rec = g.diagnose(FakeClient([[_tool_block(good())]]), PID, ANSWER, model="claude-opus-5-5")
    assert rec["cost_usd"] == pytest.approx((10 * 4 + 5 * 20) / 1_000_000)   # 가짜 응답: 입력 10, 출력 5 토큰


def test_usage_summary_and_report(tmp_path):
    import usage_cost as U
    import usage_report
    recs = [{"n_calls": 1, "cost_usd": 0.05, "usage": {"input_tokens": 100, "output_tokens": 10}},
            {"n_calls": 2, "model": "claude-opus-5-5", "raw_responses": [
                {"usage": {"input_tokens": 1000, "output_tokens": 100}},
                {"usage": {"input_tokens": 1000, "output_tokens": 100}}],
             "usage": {"input_tokens": 2000, "output_tokens": 200}}]
    s = U.summarize(recs)
    assert s["records"] == 2 and s["calls"] == 3 and s["input_tokens"] == 2100
    assert s["cost_usd"] == pytest.approx(0.05 + 0.012, abs=1e-4)
    p = tmp_path / "r.jsonl"
    p.write_text("\n".join(json.dumps(r) for r in recs), encoding="utf-8")
    assert "| r.jsonl | 2 | 3 | 2,100 | 210 | $0.06 |" in usage_report.main([str(p)])


def test_validate_rejects_r3_on_incomplete_answer():
    """중간에 멈춘(미완) 답안에는 R3를 붙이지 않는다 (grader 1.4)."""
    p = good()
    p.update(response_complete=False, main_error_code="R3")
    issues = g.validate(p, ANSWER, ["R3", "R8"], True)
    assert any("미완 답안" in i and "R3" in i for i in issues)
    p["response_complete"] = True
    assert not any("미완 답안" in i for i in g.validate(p, ANSWER, ["R3", "R8"], True))


def test_sanitize_error_criterion_to_int():
    """1.5: error_criterion도 matched_criterion처럼 정수로 정리하고, 없으면 칸을 만들지 않는다."""
    import rv2_grader
    res, _ = rv2_grader.sanitize({"lines": [
        {"no": 1, "student_text": "a", "judgment": "wrong", "matched_criterion": "4", "error_criterion": "①"},
        {"no": 2, "student_text": "b", "judgment": "ok", "matched_criterion": 2}],
        "math_result_correct": False, "input_status": "confirmed"}, mode="grade_only")
    assert res["lines"][0]["matched_criterion"] == 4 and res["lines"][0]["error_criterion"] == 1
    assert "error_criterion" not in res["lines"][1]
    res2, _ = rv2_grader.sanitize({"lines": [
        {"no": 1, "student_text": "a", "judgment": "wrong", "matched_criterion": 4, "violated_criterion": "1"}],
        "math_result_correct": False, "input_status": "confirmed"}, mode="grade_only")
    assert res2["lines"][0]["violated_criterion"] == 1   # 1.7: 코드북 v3.1 이름


def test_dataset_v31_prompt(tmp_path, monkeypatch):
    """R-v3.1 사본: 규칙 12 미완, 13 주 코드 선정, R4 보류 등"""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "experiments"))
    import build_dataset_v31
    import rv2_codebook
    from prompts import rv2
    dst = tmp_path / "v31.xlsx"
    log = build_dataset_v31.build(dst=str(dst))
    assert log and all(row[5].startswith(("코드북 R v3.1", "코드북 R v3.2")) for row in log)
    mats = rv2_codebook.load(str(dst))
    assert mats["codebook_version"] == "R-v3.2"   # 엑셀은 R-v3.1, field_additions.json이 R v3.2로 덮음
    rules = {str(r["번호"]): r for r in mats["prompt_rules"]}
    assert rules["13"]["규칙"].startswith("코드 후보가 둘 이상일 때") and rules["12"]["규칙"].startswith("중단된 답안")
    assert "규칙 13에 따른다" in rules["11"]["설명"] and "답안 상태" not in rules
    assert "R4" not in rv2.allowed_codes(mats, "INV-R-07")
    p7 = rv2.build_prompt(mats, "INV-R-07")["user_template"]
    assert "0이 아니기만 하면 된다고 보아 같은 부호 조건을 빠뜨리면 R2" in p7 and "- 주의: 포함 항목과 문구가 겹쳐도" in p7
    assert "(판정 규칙 12)" in p7 and "결론만 쓴 답은 판정 규칙 13을 따른다" in rv2.build_prompt(mats, "INV-R-03")["user_template"]
    assert "main_error_code에 적고" not in p7 and "wrong 줄이 없으면" not in p7 and "code_candidates" in p7
    assert "code_candidates" in rv2.tool_schema("with_codebook")["input_schema"]["required"]
    assert "c = 3/a로 읽으면 R6" in rv2.build_prompt(mats, "INV-R-02")["user_template"]
    base = rv2.build_prompt(rv2_codebook.load(), "INV-R-07")["user_template"]
    assert "(판정 규칙 12)" in base and "- 주의:" not in base   # 원래 자료(R-v3)로는 그대로


def test_code_candidates_normalized():
    import rv2_grader
    out = rv2_grader.normalize_result({"code_candidates": '[{"code": "r5", "reason": "x"}, "R1", {"code": ""}]'})
    assert out["code_candidates"] == [{"code": "R5", "reason": "x"}, {"code": "R1"}]
    assert "code_candidates" not in rv2_grader.normalize_result({})


# materials/field_additions.json

def test_field_additions_add_g1_without_touching_kit(tmp_path, monkeypatch):
    import rv2_codebook
    monkeypatch.setenv("RV2_STATEMENTS", "excel")   # 엑셀 발문으로 비교 (기본은 문항지 발문, 아래)
    base = rv2_codebook.load(rv2_codebook.XLSX_PATH)
    assert "INV-R-G1" in {p["problem_id"] for p in base["problems"]}
    assert rv2_codebook.allowed_codes("INV-R-G1") == ["R4"] and len(rv2_codebook.lines_for("INV-R-G1")) == 5
    # 엑셀 문항은 그대로: 추가를 끈 것과 G1 말고는 같다
    monkeypatch.setattr(rv2_codebook, "ADDITIONS_PATH", "")
    plain = rv2_codebook.load(rv2_codebook.XLSX_PATH)
    assert plain["additions"] is None and plain["figures"] == {}
    # 문항지 발문은 학생 화면용 칸에만 들어가고 채점용 '문항'은 엑셀 그대로다
    shown = [dict(p) for p in base["problems"] if p["problem_id"] != "INV-R-G1"]
    for p in shown:
        for k in ("문항_문항지", "표", "제시_풀이", "시간"):
            p.pop(k, None)
    # 정답은 INV-R-03만 바뀐다 (12/4 확인요청 회신: 정답 주석)
    p03 = [p for p in shown if p["problem_id"] == "INV-R-03"][0]
    assert "⑥만 올바르게 지적하면" in p03["정답"]
    p03["정답"] = [p for p in plain["problems"] if p["problem_id"] == "INV-R-03"][0]["정답"]
    assert shown == plain["problems"]
    by = {p["problem_id"]: p for p in base["problems"]}
    assert by["INV-R-03"]["제시_풀이"][0].startswith("① 모든 함수는") and len(by["INV-R-03"]["제시_풀이"]) == 6
    # [3분] 표기는 time_label로만
    assert by["INV-R-01"]["시간"] == "3분" and by["INV-R-09"]["시간"] == "5분"
    sv = {p["id"]: p for p in rv2_codebook.problems_for_server_db()}
    assert sv["INV-R-07"]["time_label"] == "4.5분"
    assert by["INV-R-01"]["표"][1] == ["f(x)", "3", "5", "1", "2", "4"]
    # 엑셀 발문으로 두면 채점 프롬프트에서 바뀌는 건 정답 주석과 기준 ⑥ 단서뿐 (코드북 R v3.2)
    u_base = p_rv2.build_prompt(base, "INV-R-03")["user_template"]
    u_plain = p_rv2.build_prompt(plain, "INV-R-03")["user_template"]
    old6, new6 = json.load(open(base["additions"]["path"], encoding="utf-8"))["line_patches"]["rows"][0]["replace"]["wrong일_때"]
    assert "INV-R-03#6" in base["additions"]["line_patched"] or new6 not in u_base
    assert u_base.replace(by["INV-R-03"]["정답"], p03["정답"]).replace(new6, old6) == u_plain
    assert "-s" not in p_rv2.build_prompt(base, "INV-R-03")["version"]
    # 기본(코드북 R v3.2): 채점 프롬프트도 문항지 발문 + 제시 풀이, 버전 끝 -s…
    monkeypatch.setattr(rv2_codebook, "ADDITIONS_PATH", base["additions"]["path"])
    monkeypatch.delenv("RV2_STATEMENTS")
    sheet = rv2_codebook.load(rv2_codebook.XLSX_PATH)
    b3 = p_rv2.build_prompt(sheet, "INV-R-03")
    assert "[제시된 학생 풀이]" in b3["user_template"] and "‘없다’" in b3["user_template"] and "-s" in b3["version"]
    lp = set(base["additions"]["line_patched"])
    assert ([r for r in base["line_judgment"] if r["problem_id"] != "INV-R-G1" and f'{r["problem_id"]}#{r["line_no"]}' not in lp]
            == [r for r in plain["line_judgment"] if f'{r["problem_id"]}#{r["line_no"]}' not in lp])
    assert base["xlsx_sha8"] == plain["xlsx_sha8"]


def test_field_additions_never_override_excel(tmp_path):
    import json
    import rv2_codebook
    mats = rv2_codebook.load(rv2_codebook.XLSX_PATH)
    mats["problems"] = [p for p in mats["problems"] if p["problem_id"] != "INV-R-G1"]
    f = tmp_path / "add.json"
    f.write_text(json.dumps({"problems": [{"problem_id": "INV-R-01", "문항": "덮어쓰기 시도"}],
                             "line_judgment": [{"problem_id": "INV-R-01", "line_no": "9", "기준_풀이": "x", "wrong일_때": "R9"}]},
                            ensure_ascii=False), encoding="utf-8")
    n_lines = len(mats["line_judgment"])
    rv2_codebook._apply_additions(mats, str(f))
    p01 = [p for p in mats["problems"] if p["problem_id"] == "INV-R-01"]
    assert len(p01) == 1 and p01[0]["문항"] != "덮어쓰기 시도" and len(mats["line_judgment"]) == n_lines


def test_g1_figure_slots_fill_when_files_arrive(tmp_path, monkeypatch):
    import rv2_codebook
    monkeypatch.setattr(rv2_codebook, "FIGURE_DIR", str(tmp_path))
    figs = rv2_codebook.figures_for("INV-R-G1")
    assert [f["label"] for f in figs] == ["ㄱ", "ㄴ", "ㄷ", "ㄹ"] and all(f["url"] is None for f in figs)
    assert rv2_codebook.figure_view("INV-R-G1") == {"image": None, "figures": [], "source": ""}
    (tmp_path / "INV-R-G1_tb_a.png").write_bytes(b"\x89PNG")
    figs = rv2_codebook.figures_for("INV-R-G1")
    assert figs[0]["url"] == "/static/problems/INV-R-G1_tb_a.png" and figs[1]["url"] is None
    v = rv2_codebook.figure_view("INV-R-G1")
    assert v["image"] is None and v["figures"] == [{"label": "ㄱ", "url": "/static/problems/INV-R-G1_tb_a.png"}]
    assert v["source"] == "출처: 동아출판 공통수학2 108쪽"
    assert rv2_codebook.figures_for("INV-R-01") == []


def test_g1_textbook_figure_sent_to_front():
    """G1 교과서 그림은 한 장으로, 출처 같이"""
    import rv2_codebook
    g1 = [p for p in rv2_codebook.problems_for_server_db() if p["id"] == "INV-R-G1"][0]
    assert g1["figure_image"] == "/static/problems/INV-R-G1_tb_all.png"
    assert g1["figure_source"] == "출처: 동아출판 공통수학2 108쪽"
    # 정답 칸의 J1, J2 메모는 학생 화면에서 studentAnswer가 지운다
    assert g1["correct_answer"].startswith("ㄱ, ㄹ (") and "J2" in g1["correct_answer"]
    assert g1["statement"].endswith("(각 함수의 공역은 치역과 같다.)")
    assert len(g1["figure_slots"]) == 4
    p01 = [p for p in rv2_codebook.problems_for_server_db() if p["id"] == "INV-R-01"][0]
    assert "figure_image" not in p01 and "figures" not in p01 and "figure_source" not in p01


def test_c1_narrow_variant(monkeypatch):
    """기본 1.14, RV2_C1=original이면 1.14-c1orig (C-1만 다름)"""
    import importlib
    from prompts import rv2 as base
    import rv2_codebook
    mats = rv2_codebook.load(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "materials", "dataset_rv31.xlsx"))
    monkeypatch.setenv("RV2_C1", "original")
    orig = importlib.reload(base)
    assert orig.PORT_VERSION == "hongsu-rv2-1.14-c1orig"
    p19 = orig.build_prompt(mats, "INV-R-03")["user_template"]
    monkeypatch.delenv("RV2_C1")
    monkeypatch.setenv("RV2_OTHER_CODES", "off")   # 1.10 그대로 비교 (1.11의 다른 R코드 칸은 아래 테스트)
    nar = importlib.reload(base)
    try:
        assert nar.PORT_VERSION == "hongsu-rv2-1.14"
        p110 = nar.build_prompt(mats, "INV-R-03")["user_template"]
        assert "실제로 쓴 경우에만 R5" in p110 and "인지하지 못한 채 통과·부정하면 R5" not in p110
        assert "결론만 쓰고 이유를 쓰지 않은 답안은 판정 규칙 13에 따라" in p110
        assert "인지하지 못한 채 통과·부정하면 R5" in p19
        old = nar.V12_CODE_RULES.split("C-2")[0]; new = nar.V12_CODE_RULES_C1_NARROW.split("C-2")[0]
        assert p110.replace(new, old) == p19
        assert "justification_reason" in nar.tool_schema("with_codebook")["input_schema"]["required"]
    finally:
        monkeypatch.delenv("RV2_OTHER_CODES")
        importlib.reload(base)


def test_other_codes_block_is_record_only(monkeypatch):
    """1.11 (RV2_OTHER_CODES=on): 문항 밖 R코드 정의와 other_code_candidates 칸만 더해지고, 1.10의 나머지 프롬프트는 그대로다."""
    import importlib
    from prompts import rv2 as base
    import rv2_codebook
    mats = rv2_codebook.load(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "materials", "dataset_rv31.xlsx"))
    monkeypatch.setenv("RV2_OTHER_CODES", "off")
    off = importlib.reload(base)
    p110 = off.build_prompt(mats, "INV-R-01")["user_template"]
    monkeypatch.setenv("RV2_OTHER_CODES", "on")
    on = importlib.reload(base)
    try:
        assert on.PORT_VERSION == "hongsu-rv2-1.13"
        b = on.build_prompt(mats, "INV-R-01")
        p111 = b["user_template"]
        block = p111[p111.index("<다른 R코드 오개념 (기록용)>"):p111.index("</다른 R코드 오개념 (기록용)>")]
        assert "R10. 역함수 표기를 역수로 읽음" in block and "R8." not in block   # 문항 코드(R8)는 빠진다
        assert b["allowed_codes"] == ["R8"]                                       # 주 코드 범위는 그대로
        stripped = p111.replace(block + "</다른 R코드 오개념 (기록용)>\n\n", "")
        line = stripped[stripped.index(',\n "other_code_candidates"'):stripped.index("[])\n}") + 3]
        assert stripped.replace(line, "") == p110
        req = on.tool_schema("with_codebook")["input_schema"]["required"]
        assert "other_code_candidates" in req
    finally:
        monkeypatch.delenv("RV2_OTHER_CODES")
        importlib.reload(base)


def test_other_code_candidates_only_on_uncoded_wrong_lines():
    """'다른 R코드' 칸은 문항 코드로 설명되지 않아 code를 비운 wrong 줄에만 남는다."""
    from tests.test_rv2_sanitize import FakeClient, _tool_block
    res = good()   # 2번 줄: wrong, R8 (문항 코드)
    res["lines"].append({"no": 3, "student_text": "f^(-1)(1)=1/3", "judgment": "wrong", "code": None,
                         "quote": "f^(-1)(1)=1/3", "reason": "역수로 읽음"})
    res["other_code_candidates"] = [
        {"code": "r10", "line": "3", "reason": "f⁻¹을 1/f로 읽음"},   # 남음: 코드 비운 wrong 줄
        {"code": "R5", "line": 2, "reason": "R8이 붙은 줄"},          # 빠짐: 문항 코드가 붙은 줄
        {"code": "R10", "line": 1, "reason": "ok 줄"},                # 빠짐: wrong이 아님
        {"code": "R10", "reason": "줄 번호 없음"},                    # 빠짐
        "R8", {"code": "X"}]
    rec = g.diagnose(FakeClient([[_tool_block(res)]]), PID, ANSWER + "\n3) f^(-1)(1)=1/3", model="claude-opus-5-5")
    assert rec["result"]["other_code_candidates"] == [{"code": "R10", "line": 3, "reason": "f⁻¹을 1/f로 읽음"}]
    assert rec["validation_issues"] == []   # 다른 R코드 칸은 재시도 사유가 아니다



def test_field_additions_r5_exclude_sentence():
    """12/4 확인요청 회신: R5 제외 조항의 '없다' 문장만 바꾼다. 그 문장이 없는 옛 자료(dataset_rv2)는 그대로."""
    import rv2_codebook
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    m31 = rv2_codebook.load(os.path.join(here, "materials", "dataset_rv31.xlsx"))
    r5 = [r for r in m31["r_codebook"] if r["code"] == "R5"][0]
    assert r5["exclude"].endswith("결론만 쓴 답은 판정 규칙 13을 따른다") and "그 자체로 R5" not in r5["exclude"]
    assert r5["exclude"].startswith("올바른 절차를 보였으나") and "R5" in m31["additions"]["codebook_patched"]
    m2 = rv2_codebook.load(os.path.join(here, "materials", "dataset_rv2.xlsx"))
    assert "R5" not in m2["additions"]["codebook_patched"]


def test_field_additions_drop_r4_hold_mark_and_mark_08_unused(monkeypatch):
    """수업안: G1이 들어가면 R4 '1차 보류' 표시를 지우고, INV-R-08은 지우지 않고 '쓰지 않음'으로 표시한다."""
    import rv2_codebook
    base = rv2_codebook.load(rv2_codebook.XLSX_PATH)
    r4 = [r for r in base["r_codebook"] if r["code"] == "R4"][0]
    assert "보류" not in r4["name"] and base["additions"]["codebook_patched"] == ["R4"]
    monkeypatch.setattr(rv2_codebook, "ADDITIONS_PATH", "")
    plain = rv2_codebook.load(rv2_codebook.XLSX_PATH)
    others = lambda m: [r for r in m["r_codebook"] if r["code"] != "R4"]   # noqa: E731
    assert others(base) == others(plain)                                    # R4 말고는 엑셀 그대로
    monkeypatch.undo()
    use = {p["id"]: p["field_use"] for p in rv2_codebook.problems_for_server_db()}
    assert use["INV-R-08"] is False and use["INV-R-G1"] is True and sum(use.values()) == 10
