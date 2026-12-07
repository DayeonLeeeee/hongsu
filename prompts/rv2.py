# -*- coding: utf-8 -*-
"""엑셀 자료로 문항별 채점 프롬프트를 만든다.

연구 키트의 prompt_builder.py(kit-1.2-20261022)를 옮긴 것으로, 자료를 엑셀에서 바로 읽고
JSON 대신 rv2_diagnose 도구로 답하게 한다는 점만 다르다. 코드북 내용은 코드에 없고 전부 엑셀에서 온다.

  mode="grade_only"     코드북 없이 줄별 정오와 이유만 (비교 실험용)
  mode="with_codebook"  그 문항의 R코드, J 수준, 기권 규칙까지

  p = build_prompt(rv2_codebook.get(), "INV-R-01", mode="with_codebook")
  user = p["user_template"].replace("{STUDENT_ANSWER}", 답안)

PORT_VERSION을 바꾸지 않고 프롬프트 문구를 고치면 tests/test_units.py의 지문 테스트가 실패한다.
버전 이력은 CHANGELOG.md.
"""
import os
import re


CODEBOOK_VERSION = "R-v2"             # 엑셀에 버전이 없을 때만 쓴다
BUILDER_VERSION = "kit-1.2-20261022"
_PORT_BASE = "hongsu-rv2-1.9"
# 기본은 1.10. RV2_C1=original이면 C-1 원문인 1.9 (비교용)
C1_NARROW = os.environ.get("RV2_C1", "").strip().lower() != "original"
# RV2_OTHER_CODES=on이면 1.11: 문항 밖 R코드를 따로 적는 칸을 연다. 현장에서는 끈다.
OTHER_CODES = os.environ.get("RV2_OTHER_CODES", "").strip().lower() in ("on", "1", "true")
if not C1_NARROW:
    PORT_VERSION = _PORT_BASE
elif OTHER_CODES:
    PORT_VERSION = "hongsu-rv2-1.11"
else:
    PORT_VERSION = "hongsu-rv2-1.10"

# 개발셋 33건(전문가 라벨)에 맞춰 더한 규칙. 사후에 맞춘 것이라 holdout으로 검증하기 전까지는 잠정이다.
V12_CODE_RULES = """<추가 판정 규칙 v1.2>
C-1 (R1/R5 경계): '한 입력에 두 값' 문제를 인지하고 다루다가 틀리면 R1,
    역함수 존재 조건 자체를 인지하지 못한 채 통과·부정하면 R5.
C-2 (± 처리): ±를 최종 답으로 제시하면 R6. 기준 풀이의 중간 단계와 일치하는 ±는 ok.
    중단된 답안은 쓰인 줄까지만 판정하고, 쓰인 줄이 모두 옳으면 코드 없이
    미완(response_complete=false)으로만 기록한다.
C-3 (근거 부재는 코드가 아님): 결론이 옳은 답안에 한해, 이 원칙이 기준 판정표의 개별 문구에 우선한다.
    옳은 결론을 반례·근거 없이 쓴 답안은 코드 없음(J와 요구충족으로만 기록).
    반례를 세우려다 틀린 경우에만 해당 코드를 부여한다.
    결론 자체가 틀린 답안(예: '잘못된 곳이 없다')은 근거 부재가 아니라 내용 오류다 (판정 규칙 11).
C-4 (대안 정답): 문항 정답에 괄호로 명시된 대안 결론도 정답으로 인정한다.
C-5 (복수 후보): 한 줄에 코드가 둘 이상 성립하면 기준 판정표 해당 줄의 규칙을
    main으로 하고 나머지는 code_candidates에 병기한다.
</추가 판정 규칙 v1.2>"""

# 1.10: C-1 문구를 코드북 v3.1의 R5 정의와 판정 규칙 13에 맞게 좁힌 것
V12_CODE_RULES_C1_NARROW = V12_CODE_RULES.replace(
    """C-1 (R1/R5 경계): '한 입력에 두 값' 문제를 인지하고 다루다가 틀리면 R1,
    역함수 존재 조건 자체를 인지하지 못한 채 통과·부정하면 R5.""",
    """C-1 (R1/R5 경계): '한 입력에 두 값' 문제를 인지하고 다루다가 틀리면 R1,
    역함수 존재 조건을 잘못 일반화한 진술(예: "함수니까 역함수가 있다")을 실제로 쓴 경우에만 R5.
    그런 진술 없이 통과시킨 답안에는 R5를 추론으로 붙이지 않는다(판정 규칙 13).
    단, 오류 찾기 문항에서 결론만 쓰고 이유를 쓰지 않은 답안은 판정 규칙 13에 따라
    기준 답 줄의 코드를 붙이고 J0으로 기록한다.""")
assert V12_CODE_RULES_C1_NARROW != V12_CODE_RULES

V12_J_RULES = """J 판정 세부 규칙 (v1.2):
1. 조건·이유를 명시했거나, 옳은 수학적 전개가 문항 목표의 조건을 완결되게 담으면 J2
   (유효한 반례 제시 포함 — 말로 풀지 않아도 된다).
2. 식 변형 전개는 있으나 조건 설명이 빠지면 J1.
3. 관련 개념을 말로 일부 언급하면 J1 (이유가 틀렸어도 개념을 다루면 J1).
4. 값 대입·읽기만 나열하거나, 조건 없는 상투어("대칭이니까", "반대로")뿐이면 J0.
   문항이 설명을 요구하는데 아무 서술이 없으면 J0.
5. 최종식 한 줄만 쓴 답안: 조건·부호 선택이 옳게 반영돼 있으면 J1, ± 미해소·미완이면 J0.
6. 중단 답안(결론 미도달)은 J0."""


def load_materials() -> dict:
    import rv2_codebook
    return rv2_codebook.get()


def _problem(mats: dict, problem_id: str) -> dict:
    for p in mats["problems"]:
        if p["problem_id"] == problem_id:
            return p
    raise KeyError(f"problem_id not found: {problem_id}")


def _lines_for(mats: dict, problem_id: str) -> list:
    return [r for r in mats["line_judgment"] if r["problem_id"] == problem_id]


def allowed_codes(mats: dict, problem_id: str) -> list:
    """01시트 주_R코드와 06시트 wrong일_때에 나오는 코드."""
    codes = set(re.findall(r"R\d+", _problem(mats, problem_id).get("주_R코드", "")))
    for r in _lines_for(mats, problem_id):
        codes |= set(re.findall(r"R\d+", r.get("wrong일_때", "") or ""))
    return sorted(codes, key=lambda c: int(c[1:]))


def _other_codes_block(mats: dict, codes: list) -> str:
    """1.11 전용. 이 문항에 없는 R코드의 이름과 정의."""
    rows = [r for r in mats["r_codebook"] if r["code"] not in codes and re.fullmatch(r"R\d+", str(r["code"]))]
    lines = [f"{r['code']}. {r['name']}: {r['definition']}" for r in rows]
    return ("아래 코드는 이 문항의 오류 코드가 아니다. lines[].code, main_error_code, code_candidates에는 쓰지 않는다.\n"
            "wrong 줄인데 이 문항의 오류 코드로는 설명되지 않아 code를 비운 줄이 있고, 그 줄의 학생 문장이 아래 오개념에 "
            "분명히 해당할 때만(판정 규칙 13처럼 인용할 수 있을 때만) other_code_candidates에 코드·그 줄 번호·근거를 적는다. "
            "이 문항의 코드가 붙은 줄에는 적지 않는다. 해당하는 줄이 없으면 [].\n" + "\n".join(lines))


def _codebook_block(mats: dict, codes: list) -> str:
    rows = [r for r in mats["r_codebook"] if r["code"] in codes]
    out = []
    for r in rows:
        out.append(
            f"{r['code']}. {r['name']}\n"
            f"- 정의: {r['definition']}\n"
            f"- 포함: {r['include']}\n"
            f"- 제외: {r['exclude']}\n"
            f"- 예시: {r['example']}"
            + (f"\n- 주의: {r['caution']}" if r.get("caution") else "")
        )
    return "\n\n".join(out)


def _j_block(mats: dict) -> str:
    rows = mats["j_codebook"]
    out = [f"{r['code']} ({r['name']}): {r['criterion']} 예: \"{r['example']}\"" for r in rows]
    out.append("내용 오류와 독립으로 판정하며, 정답에도 붙인다. "
               "문항이 이유를 요구하지 않으면 not_applicable.")
    out.append(V12_J_RULES)
    return "\n".join(out)


def _criteria_block(mats: dict, problem_id: str, with_codes: bool) -> str:
    out = []
    for r in _lines_for(mats, problem_id):
        line = f"기준{r['line_no']}. {r['기준_풀이']}"
        w = (r.get("wrong일_때") or "").strip()
        if w and with_codes:
            line += f"   — wrong일 때: {w}"
        out.append(line)
    return "\n".join(out)


def _incomplete_rule_ref(mats: dict) -> str:
    """판정 절차 4번이 가리키는 미완 처리 규칙. 보통 판정 규칙 12이고, '답안 상태'로 이름이 바뀐 자료면 그 이름."""
    nums = {str(r.get("번호")) for r in mats.get("prompt_rules", [])}
    return "판정 규칙 '답안 상태'" if "답안 상태" in nums else "판정 규칙 12"


def _rules_block(mats: dict, with_codes: bool) -> str:
    skip_for_grade_only = {"5", "9", "10"}  # 코드 선택, 오탐 검사, 피드백 규칙
    out = []
    for r in mats["prompt_rules"]:
        if not with_codes and str(r["번호"]) in skip_for_grade_only:
            continue
        out.append(f"{r['번호']}. {r['규칙']} — {r['설명']}")
    return "\n".join(out)


SCHEMA_GRADE_ONLY = """{
 "lines": [{"no": 1, "student_text": "...", "matched_criterion": 2 또는 null,
            "judgment": "ok|wrong|depends", "violated_criterion": "wrong이면 이 줄의 오류가 어긴 기준 번호, 아니면 null",
            "quote": "wrong이면 원문 인용, 아니면 null",
            "reason": "wrong이면 무엇이 왜 틀렸는지 한 문장", "depends_on": 원인 줄 번호 또는 null}],
 "math_result_correct": true,
 "input_status": "confirmed|not_attempted|unreadable",
 "notes": ""
}"""

SCHEMA_WITH_CODEBOOK = """{
 "lines": [{"no": 1, "student_text": "...", "matched_criterion": 2 또는 null,
            "judgment": "ok|wrong|depends", "violated_criterion": "wrong이면 이 줄의 오류가 어긴 기준 번호, 아니면 null",
            "code": "R코드 또는 null",
            "quote": "wrong이면 원문 인용, 아니면 null",
            "reason": "판정 근거 한 문장", "depends_on": 원인 줄 번호 또는 null}],
 "main_error_code": "첫 독립 wrong 줄의 R코드, 없으면 null",
 "justification_level": "J0|J1|J2|not_applicable",
 "justification_reason": "J를 그렇게 판정한 근거 한 문장",
 "math_result_correct": true,
 "input_status": "confirmed|not_attempted|unreadable",
 "review_needed": false,
 "review_reason": "",
 "response_complete": true 또는 false (문항의 요구 항목을 모두 썼으면 true),
 "missing_criteria": [대응하는 학생 풀이가 없는 기준 번호들, 없으면 []],
 "code_candidates": [{"code": "R코드", "reason": "근거 한 문장"}] (main_error_code 줄에 함께 성립한 다른 코드 후보, 없으면 [])
}"""


TOOL_NAME = "rv2_diagnose"

# 1.3: 응답을 파싱할 수 있게만 하는 규칙. 판정 기준과 코드북 내용은 건드리지 않는다.
#
# 1.3에서 뺀 규칙 두 개. 줄을 나누는 방식이 바뀌어 줄별 판정에 영향을 줄 수 있어서 넣지 않았다.
# 되돌리려면 FORMAT_RULES의 "- lines의 각 원소는 ..." 다음 줄에 넣고 PORT_VERSION을 올린다.
# 변경 이력을 정리할 때 반드시 함께 보고할 것.
#   - 학생 답안의 줄 하나 = lines 원소 하나.
#   - 여러 줄을 한 원소에 합치지 않는다. ("lines의 각 원소는 ..." 규칙 끝에 붙어 있던 문장)
FORMAT_RULES = """<출력 형식 규칙>
- lines의 각 원소는 반드시 위 구조의 객체다. 줄을 문자열로 요약해 넣지 않는다.
- true/false는 따옴표 없는 불리언으로 쓴다 ("true" 같은 문자열 금지).
- 필드에 값이 없으면 null을 쓴다 ("null" 같은 문자열 금지). 학생 답안을 인용할 때는 학생이 쓴 글자 그대로 쓴다.
- judgment는 ok, wrong, depends 중 하나를 소문자로 쓴다.
- 번호 필드(no, matched_criterion, violated_criterion, depends_on, missing_criteria의 원소)는 정수로 쓴다 (①, "3" 금지).
- 도구를 호출할 수 없는 경우에만, 위 구조의 JSON 객체 하나를 ```json 블록으로 출력하고 그 밖에는 아무것도 쓰지 않는다.
</출력 형식 규칙>"""

_LINE_PROPS = {
    "no": {"type": "integer", "description": "줄 번호 (학생 번호 매김/줄바꿈 순서, 1부터)"},
    "student_text": {"type": "string"},
    "matched_criterion": {"type": ["integer", "null"], "description": "대응되는 기준 번호, 없으면 null"},
    "judgment": {"type": "string", "enum": ["ok", "wrong", "depends"]},
    # 어느 기준에 해당하는지(matched_criterion)와 어느 기준을 어겼는지를 따로 둔다.
    # 코드북의 error_criterion은 여기의 matched_criterion과 같다.
    "violated_criterion": {"type": ["integer", "null"], "description": "wrong이면 이 줄의 오류가 어긴 기준 번호, 아니면 null"},
    "quote": {"type": ["string", "null"], "description": "wrong이면 학생 답안 원문 인용, 아니면 null"},
    "reason": {"type": ["string", "null"]},
    "depends_on": {"type": ["integer", "null"], "description": "depends면 원인 줄 번호"},
}


def tool_schema(mode: str) -> dict:
    """SCHEMA_* 텍스트와 같은 필드를 tool input_schema로."""
    line_props = dict(_LINE_PROPS)
    props = {
        "math_result_correct": {"type": "boolean"},
        "input_status": {"type": "string", "enum": ["confirmed", "not_attempted", "unreadable"]},
    }
    required = ["lines", "math_result_correct", "input_status"]
    if mode == "with_codebook":
        line_props["code"] = {"type": ["string", "null"], "description": "R코드 또는 null"}
        props.update({
            "main_error_code": {"type": ["string", "null"], "description": "첫 독립 wrong 줄의 R코드, 없으면 null"},
            "justification_level": {"type": "string", "enum": ["J0", "J1", "J2", "not_applicable"]},
            "justification_reason": {"type": "string", "description": "J를 그렇게 판정한 근거 한 문장"},
            "review_needed": {"type": "boolean"},
            "review_reason": {"type": "string"},
            "response_complete": {"type": "boolean",
                                  "description": "문항의 요구 항목을 모두 썼으면 true, 중단·누락이 있으면 false"},
            "missing_criteria": {"type": "array", "items": {"type": "integer"},
                                 "description": "대응하는 학생 풀이가 없는 기준 번호 (코드 아님, 피드백용). 없으면 []"},
            "code_candidates": {"type": "array",
                                "items": {"type": "object",
                                          "properties": {"code": {"type": "string"}, "reason": {"type": "string"}},
                                          "required": ["code"]},
                                "description": "main_error_code 줄에 함께 성립한 다른 코드 후보와 근거, 없으면 []"},
        })
        required += ["main_error_code", "justification_level", "justification_reason", "review_needed",
                     "response_complete", "missing_criteria", "code_candidates"]
        if OTHER_CODES and C1_NARROW:
            props["other_code_candidates"] = {
                "type": "array",
                "items": {"type": "object",
                          "properties": {"code": {"type": "string"}, "line": {"type": ["integer", "null"]},
                                         "reason": {"type": "string"}},
                          "required": ["code"]},
                "description": "이 문항의 코드로 설명되지 않아 code를 비운 wrong 줄이 다른 R코드 오개념에 해당할 때 코드·그 줄 번호·근거, 없으면 []"}
            required.append("other_code_candidates")
    else:
        props["notes"] = {"type": "string"}
    props["lines"] = {"type": "array", "items": {"type": "object", "properties": line_props,
                                                 "required": ["no", "student_text", "judgment"]}}
    return {
        "name": TOOL_NAME,
        "description": "학생 답안을 줄별로 판정하고 (코드북 모드면) R코드·J수준을 기록한다.",
        "input_schema": {"type": "object", "properties": props, "required": required},
    }


def _statement_extras(p: dict) -> str:
    """문항지 발문으로 채점할 때(RV2_STATEMENTS=sheet)만 함숫값 표와 제시된 풀이를 글로 붙인다. 기본은 빈 문자열."""
    out = ""
    if "문항_원본" not in p:
        return out
    if p.get("표"):
        out += "[표]\n" + "\n".join(" | ".join(r) for r in p["표"]) + "\n"
    if p.get("제시_풀이"):
        out += "[제시된 학생 풀이]\n" + "\n".join(p["제시_풀이"]) + "\n"
    return out


def build_prompt(mats: dict, problem_id: str, mode: str = "with_codebook") -> dict:
    assert mode in ("grade_only", "with_codebook")
    p = _problem(mats, problem_id)
    with_codes = (mode == "with_codebook")
    codes = allowed_codes(mats, problem_id) if with_codes else []

    system = (
        "당신은 고등학교 공통수학2 「함수와 그래프」 역함수 단원의 서술형 채점자입니다. "
        "아래에 주어진 자료만 사용해 판정하며, 자료에 없는 오류 코드를 만들지 않습니다. "
        "모든 wrong 판정은 학생 답안 원문 인용으로 뒷받침해야 합니다."
    )

    parts = []
    if with_codes:
        parts.append("<이 문항의 오류 코드>\n" + _codebook_block(mats, codes) + "\n</이 문항의 오류 코드>")
        parts.append("<근거 수준>\n" + _j_block(mats) + "\n</근거 수준>")

    parts.append(
        "<문항>\n"
        f"{p['문항']}\n"
        + _statement_extras(p) +
        f"정답: {p['정답']} / 요구 항목: {p['required_evidence']}\n"
        "</문항>"
    )
    parts.append("<줄별 기준 판정표>\n" + _criteria_block(mats, problem_id, with_codes) + "\n</줄별 기준 판정표>")
    parts.append("<판정 규칙>\n" + _rules_block(mats, with_codes) + "\n</판정 규칙>")
    if with_codes:
        parts.append(V12_CODE_RULES_C1_NARROW if C1_NARROW else V12_CODE_RULES)
        if OTHER_CODES and C1_NARROW:
            parts.append("<다른 R코드 오개념 (기록용)>\n" + _other_codes_block(mats, codes) + "\n</다른 R코드 오개념 (기록용)>")

    steps = [
        "1) 학생 답안을 줄로 나눈다 (학생의 번호 매김 또는 줄바꿈을 따른다)",
        "2) 각 줄을 기준 판정표의 기준에 대응시키고 ok/wrong/depends 판정"
        " — 어떤 기준에도 대응되지 않는 줄은 수학적 정오만 판정",
    ]
    if with_codes:
        steps += [
            "3) wrong 줄에는 원문 인용과 함께 코드 부여."
            " 기준 판정표로 설명되지 않는 오류는 코드를 억지로 고르지 말고 review_needed=true",
            # 누락은 인용할 원문이 없어서 missing_criteria에만 적는다
            "4) 학생 풀이가 대응하지 않는 기준은 wrong 줄로 만들지 말고 missing_criteria에 기준 번호를 적는다"
            " (인용할 원문이 없으므로). 누락·중단은 코드 없이"
            f" response_complete=false로만 기록한다 ({_incomplete_rule_ref(mats)})",
            "5) 풀이 전체의 근거 수준(J) 판정",
        ]
        schema = SCHEMA_WITH_CODEBOOK
        if OTHER_CODES and C1_NARROW:
            schema = schema.rstrip()[:-1].rstrip() + (',\n "other_code_candidates": [{"code": "R코드", "line": 줄 번호, "reason": "근거 한 문장"}]'
                                                      ' (이 문항의 코드로 설명되지 않아 code를 비운 wrong 줄이 다른 R코드 오개념에 해당할 때만, 없으면 [])\n}')
    else:
        steps += ["3) wrong 줄에는 원문 인용과 함께 무엇이 왜 틀렸는지 한 문장으로 서술"]
        schema = SCHEMA_GRADE_ONLY
    parts.append("판정 절차:\n" + "\n".join(steps))
    parts.append(f"반드시 {TOOL_NAME} 도구로만 응답하세요. 필드 구조:\n" + schema)
    parts.append(FORMAT_RULES)
    parts.append("<학생 답안>\n{STUDENT_ANSWER}\n</학생 답안>")

    return {
        "system": system,
        "user_template": "\n\n".join(parts),
        "version": f"{mats.get('codebook_version') or CODEBOOK_VERSION}-{mode}-{BUILDER_VERSION}"
                   f"-{PORT_VERSION}-x{mats.get('xlsx_sha8', 'na')}"
                   # 문항지 발문으로 채점했으면 -s를 붙여 구분한다
                   + (f"-s{(mats.get('additions') or {}).get('patches_sha8')}"
                      if (mats.get('additions') or {}).get('statement_patched') else ""),
        "allowed_codes": codes,
        "problem_id": problem_id,
    }


if __name__ == "__main__":
    import sys
    mats = load_materials()
    pid = sys.argv[1] if len(sys.argv) > 1 else "INV-R-01"
    mode = sys.argv[2] if len(sys.argv) > 2 else "with_codebook"
    built = build_prompt(mats, pid, mode)
    print(f"# version: {built['version']} / allowed: {built['allowed_codes']}\n")
    print("[SYSTEM]\n" + built["system"] + "\n")
    print("[USER]\n" + built["user_template"])
