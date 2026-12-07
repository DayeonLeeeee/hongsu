# coding: utf-8
"""채점 한 건: 프롬프트를 만들어 모델을 부르고, 응답을 정리하고 검증한다.

검증(인용문이 답안에 있는지, 허용 코드인지)에 걸리면 이유를 붙여 한 번 다시 부른다.
고칠 수 없는 형식 문제는 버리지 않고 issues로 남겨 재시도하거나 검수로 보낸다.
판단은 모델이 하고 검증은 코드가 한다.

환경변수:
  RV2_MODEL        기본 claude-opus-5-5
  RV2_MAX_TOKENS   기본 8000 (2000이면 thinking 모델 응답이 잘린다)
  RV2_TEMPERATURE  비우면 모델별 기본값, "none"이면 보내지 않음
  RV2_TOOL_CHOICE  비우면 모델별 기본값, "tool"은 도구 호출 강제, "auto"는 강제 안 함
"""
import datetime
import json
import os
import re
import subprocess
from typing import Any, Dict, Optional, Tuple

import rv2_codebook
import usage_cost
from prompts import rv2 as p_rv2

# 도구 호출 강제를 거부하는 모델은 "auto", temperature를 받지 않는 모델은 None
MODEL_DEFAULTS: Dict[str, dict] = {
    "claude-opus-5-5":  {"tool_choice": "auto", "temperature": None},
    "claude-haiku-5-5": {"tool_choice": "tool", "temperature": None},
    "claude-opus-4-6":  {"tool_choice": "tool", "temperature": 0.0},
    "claude-haiku-4-5": {"tool_choice": "tool", "temperature": 0.0},
}
_FALLBACK_DEFAULTS: dict = {"tool_choice": "tool", "temperature": 0.0}


def model_defaults(model: str) -> dict:
    for k, v in MODEL_DEFAULTS.items():
        if model == k or model.startswith(k + "-"):
            return v
    return _FALLBACK_DEFAULTS


RV2_MODEL = os.environ.get("RV2_MODEL", "claude-opus-5-5")
RV2_MAX_TOKENS = int(os.environ.get("RV2_MAX_TOKENS", "8000"))
_defaults = model_defaults(RV2_MODEL)

_t = os.environ.get("RV2_TEMPERATURE")
if _t is None:
    RV2_TEMPERATURE = _defaults["temperature"]
else:
    RV2_TEMPERATURE = None if _t.strip().lower() == "none" else float(_t)

RV2_TOOL_CHOICE = (os.environ.get("RV2_TOOL_CHOICE") or _defaults["tool_choice"]).strip().lower()
if RV2_TOOL_CHOICE not in ("tool", "auto"):
    RV2_TOOL_CHOICE = _defaults["tool_choice"]

# 정제, 검증, 재시도 로직을 바꾸면 올린다. 값이 다르면 프롬프트가 같아도 결과를 바로 비교하지 않는다. 이력은 CHANGELOG.md.
GRADER_VERSION = "rv2-grader-1.9"

USAGE_KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


_COMMIT: Optional[str] = None
_COMMIT_DONE = False


def code_commit() -> Optional[str]:
    """채점에 쓴 코드의 git 커밋 12자리. RAILWAY_GIT_COMMIT_SHA, GIT_COMMIT, 로컬 git 순으로 본다.
    커밋하지 않은 수정이 있으면 '+dirty'를 붙인다."""
    global _COMMIT, _COMMIT_DONE
    if _COMMIT_DONE:
        return _COMMIT
    sha = os.environ.get("RAILWAY_GIT_COMMIT_SHA") or os.environ.get("GIT_COMMIT")
    if sha:
        _COMMIT = sha.strip()[:12]
    else:
        here = os.path.dirname(os.path.abspath(__file__))
        try:
            run = lambda *a: subprocess.run(["git", *a], cwd=here, capture_output=True, text=True,  # noqa: E731
                                            timeout=5, check=True).stdout.strip()
            _COMMIT = run("rev-parse", "--short=12", "HEAD")
            if run("status", "--porcelain", "--untracked-files=no"):
                _COMMIT += "+dirty"
        except Exception:
            _COMMIT = None
    _COMMIT_DONE = True
    return _COMMIT


def norm(s: str) -> str:
    """공백을 전부 뺀다."""
    return re.sub(r"\s+", "", s or "")


def _to_int(v: Any) -> Optional[int]:
    """'5', 5, '⑤', '기준5'를 모두 5로. 못 읽으면 None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):  # 3.5는 None
        return int(v) if v.is_integer() else None
    s = str(v or "").strip()
    if re.fullmatch(r"\d+\.\d+", s):
        f = float(s)
        return int(f) if f.is_integer() else None
    if s and s[0] in _CIRCLED:
        return _CIRCLED[s[0]]
    m = re.search(r"\d+", s)
    return int(m.group(0)) if m else None


_CIRCLED = {c: i + 1 for i, c in enumerate("①②③④⑤⑥⑦⑧⑨⑩")}


def normalize_result(parsed: dict) -> dict:
    """response_complete, missing_criteria 등의 형식을 맞춘다. 모델이 빼먹은 값은 추정하지 않고 None으로 둔다."""
    if not isinstance(parsed, dict):
        return parsed
    mc = parsed.get("missing_criteria")
    if not isinstance(mc, list):
        mc = [] if mc in (None, "", "null") else [mc]
    parsed["missing_criteria"] = sorted({n for n in (_to_int(x) for x in mc) if n is not None})
    rc = parsed.get("response_complete")
    if isinstance(rc, str):
        rc = {"true": True, "false": False}.get(rc.strip().lower())
    parsed["response_complete"] = rc if isinstance(rc, bool) else None
    if "stopped_midway" in parsed:
        sm = parsed.get("stopped_midway")
        if isinstance(sm, str):
            sm = {"true": True, "false": False}.get(sm.strip().lower())
        parsed["stopped_midway"] = sm if isinstance(sm, bool) else None
    if "code_candidates" in parsed:
        cc = _maybe_json(parsed.get("code_candidates"))
        if not isinstance(cc, list):
            cc = [] if cc in (None, "", "null") else [cc]
        out = []
        for c in cc:
            c = _maybe_json(c)
            if isinstance(c, str) and c.strip():
                c = {"code": c}
            if isinstance(c, dict) and str(c.get("code") or "").strip():
                out.append({**c, "code": str(c["code"]).strip().upper()})
        parsed["code_candidates"] = out
    if "other_code_candidates" in parsed:
        oc = _maybe_json(parsed.get("other_code_candidates"))
        if not isinstance(oc, list):
            oc = [] if oc in (None, "", "null") else [oc]
        out = []
        for c in oc:
            c = _maybe_json(c)
            if isinstance(c, str) and c.strip():
                c = {"code": c}
            if isinstance(c, dict) and re.fullmatch(r"R\d+", str(c.get("code") or "").strip().upper()):
                out.append({**c, "code": str(c["code"]).strip().upper(), "line": _to_int(c.get("line"))})
        parsed["other_code_candidates"] = out
    return parsed


# 코드 필드(code, main_error_code)에서 '값 없음'으로 보는 문자열
_NULL_WORDS = {"", "null", "none", "nil", "n/a", "na", "-", "없음", "해당없음", "해당 없음"}
# 텍스트 필드(quote, reason)는 학생이 실제로 '없음', '-'라고 쓴 인용일 수 있어 최소한만 null로 본다
_TEXT_NULL_WORDS = {"", "null", "none"}
_JUDGMENTS = {"ok", "wrong", "depends"}
_J_LEVELS = {"J0", "J1", "J2"}
_INPUT_STATUS = {"confirmed", "not_attempted", "unreadable"}


def _to_bool(v: Any) -> Optional[bool]:
    """못 읽으면 None."""
    if isinstance(v, bool):
        return v
    if isinstance(v, int) and v in (0, 1):
        return bool(v)
    if isinstance(v, str):
        return {"true": True, "false": False, "yes": True, "no": False,
                "1": True, "0": False}.get(v.strip().lower())
    return None


def _to_null_or_str(v: Any, null_words: set = _NULL_WORDS) -> Optional[str]:
    """'null'이나 ''처럼 빈 값이면 None."""
    if v is None:
        return None
    s = str(v)
    return None if s.strip().lower() in null_words else s


def _maybe_json(v: Any) -> Any:
    """문자열로 온 JSON을 푼다. 못 풀면 그대로."""
    if isinstance(v, str):
        s = v.strip()
        if s[:1] in "{[":
            try:
                return json.loads(s)
            except (json.JSONDecodeError, ValueError):
                pass
    return v


def _clean_line(ln: dict, pos: int, issues: list) -> dict:
    """pos는 lines 안 위치(1부터)로, 사유에 줄 번호가 없을 때 쓴다."""
    out = dict(ln)
    no = _to_int(ln.get("no"))
    if no is None:
        issues.append(f"lines[{pos}]: 줄 번호(no) 없음 또는 해석 불가: {ln.get('no')!r}")
    out["no"] = no
    j = str(ln.get("judgment") or "").strip().lower()
    if j not in _JUDGMENTS:
        issues.append(f"line {no if no is not None else f'#{pos}'}: judgment 값이 ok/wrong/depends가 아님: "
                      f"{ln.get('judgment')!r}")
    out["judgment"] = j or None
    out["student_text"] = "" if ln.get("student_text") is None else str(ln.get("student_text"))
    for k in ("quote", "reason"):
        if k in ln:
            out[k] = _to_null_or_str(ln.get(k), _TEXT_NULL_WORDS)
    if "code" in ln:
        c = _to_null_or_str(ln.get("code"))
        out["code"] = c.strip().upper() if c else None
    for k in ("matched_criterion", "violated_criterion", "error_criterion"):   # error_criterion은 예전 결과용
        if k in ln:
            out[k] = _to_int(ln.get(k))
    if "depends_on" in ln:
        dep = _maybe_json(ln.get("depends_on"))
        if isinstance(dep, list):  # 원인 줄이 여럿이면 그대로 둔다
            out["depends_on"] = [n for n in (_to_int(x) for x in dep) if n is not None] or None
        else:
            out["depends_on"] = _to_int(dep) if dep is not None else None
    return out


def sanitize(parsed: Any, mode: str = "with_codebook") -> Tuple[Optional[dict], list]:
    """(정리된 dict, issues)를 돌려준다.

    문자열 불리언, 'null', 대소문자, '③' 같은 번호는 고친다. 고칠 수 없으면 issues에 남기고,
    diagnose()가 그걸로 한 번 다시 부른다.
    """
    issues = []
    parsed = _maybe_json(parsed)
    if not isinstance(parsed, dict):
        return {}, [f"응답이 객체(dict)가 아님: {type(parsed).__name__}"]
    out = dict(parsed)

    lines = _maybe_json(parsed.get("lines"))
    if lines is None:
        issues.append("lines 없음")
        lines = []
    elif not isinstance(lines, list):
        issues.append(f"lines가 리스트가 아님: {type(lines).__name__}")
        lines = []
    clean_lines = []
    for i, ln in enumerate(lines, 1):
        ln = _maybe_json(ln)
        if not isinstance(ln, dict):
            preview = str(ln)[:40]
            issues.append(f"lines[{i}]: 줄이 객체가 아님 ({type(ln).__name__}: {preview!r})")
            continue
        clean_lines.append(_clean_line(ln, i, issues))
    out["lines"] = clean_lines

    mrc = _to_bool(parsed.get("math_result_correct"))
    if mrc is None:
        issues.append(f"math_result_correct 해석 불가: {parsed.get('math_result_correct')!r}")
    out["math_result_correct"] = mrc

    st = str(parsed.get("input_status") or "confirmed").strip().lower()
    if st not in _INPUT_STATUS:
        issues.append(f"input_status 값 오류: {parsed.get('input_status')!r}")
        st = "confirmed"
    out["input_status"] = st

    if mode == "with_codebook":
        mec = _to_null_or_str(parsed.get("main_error_code"))
        out["main_error_code"] = mec.strip().upper() if mec else None

        jl = _to_null_or_str(parsed.get("justification_level"))
        jl = jl.strip() if jl else jl
        if jl is None:
            issues.append("justification_level 없음")
        elif jl.upper() in _J_LEVELS:
            jl = jl.upper()
        elif jl.lower().replace(" ", "_") == "not_applicable":
            jl = "not_applicable"
        else:
            issues.append(f"justification_level 값 오류: {jl!r}")
        out["justification_level"] = jl

        rn = _to_bool(parsed.get("review_needed"))
        out["review_needed"] = bool(rn) if rn is not None else False
        rr = parsed.get("review_reason")
        out["review_reason"] = "" if rr is None else str(rr)

    out = normalize_result(out)
    return out, issues


def extract_result(content_blocks: list) -> Tuple[Optional[dict], str]:
    """(결과, 출처)를 돌려준다. tool_use 블록을 먼저 보고, 없으면 텍스트 안의 JSON을 찾는다."""
    texts = []
    for b in content_blocks or []:
        btype = getattr(b, "type", None) if not isinstance(b, dict) else b.get("type")
        if btype == "tool_use":
            inp = getattr(b, "input", None) if not isinstance(b, dict) else b.get("input")
            return (dict(inp) if isinstance(inp, dict) else inp), "tool"
        if btype == "text":
            texts.append(getattr(b, "text", None) if not isinstance(b, dict) else b.get("text"))
    for t in texts:
        if not t:
            continue
        m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", t, re.S)
        cand = m.group(1) if m else None
        if cand is None and "{" in t and "}" in t:
            cand = t[t.index("{"): t.rindex("}") + 1]
        if cand:
            try:
                obj = json.loads(cand)
                if isinstance(obj, dict):
                    return obj, "text"
            except (json.JSONDecodeError, ValueError):
                continue
    return None, "none"


def validate(parsed: dict, answer_text: str, allowed: list, with_codes: bool,
             criteria_nos: Optional[list] = None) -> list:
    """실패 사유 목록. 비어 있으면 통과."""
    issues = []
    na = norm(answer_text)
    for ln in parsed.get("lines", []) or []:
        if not isinstance(ln, dict):
            continue
        if ln.get("judgment") == "wrong":
            q = ln.get("quote") or ""
            if not q:
                issues.append(f"line {ln.get('no')}: wrong인데 quote 없음")
            elif norm(q) not in na:
                issues.append(f"line {ln.get('no')}: quote가 답안 원문에 없음")
            if with_codes:
                c = ln.get("code")
                if c and c not in allowed:
                    issues.append(f"line {ln.get('no')}: 허용 밖 코드 {c}")
    if with_codes:
        mec = parsed.get("main_error_code")
        if mec and mec not in allowed:
            issues.append(f"main_error_code 허용 밖: {mec}")
    # 미완 답안에는 R3를 붙이지 않는다 (규칙 12). 고치지 않고 재시도로 보낸다.
    if with_codes and parsed.get("response_complete") is False and parsed.get("main_error_code") == "R3":
        issues.append("미완 답안(response_complete=false)에 R3를 붙임 — 미완 답안은 R3 대신 코드 없이 미완으로 기록할 것")
    if criteria_nos:
        bad = [n for n in (parsed.get("missing_criteria") or []) if n not in criteria_nos]
        if bad:
            issues.append(f"missing_criteria에 기준 판정표에 없는 번호: {bad} (가능: {criteria_nos})")
    return issues


def steps_to_answer_text(steps: list) -> str:
    """[{index, text}]를 '1) ...' 줄로. 줄 번호가 단계 번호와 같아진다."""
    out = []
    for i, s in enumerate(steps or []):
        idx = s.get("index", i + 1)
        txt = (s.get("text") or "").strip()
        if txt:
            out.append(f"{idx}) {txt}")
    return "\n".join(out)


def _dump_content(resp: Any) -> list:
    out = []
    for b in getattr(resp, "content", []) or []:
        try:
            out.append(b.model_dump())
        except Exception:
            out.append({"type": getattr(b, "type", "?"), "repr": repr(b)})
    return out


def _call(client: Any, model: str, system: str, user: str, tool: dict, max_tokens: int,
          temperature: Optional[float], tool_choice: Optional[str] = None) -> Tuple[Optional[dict], dict]:
    tool_choice = tool_choice or RV2_TOOL_CHOICE
    kw = dict(model=model, max_tokens=max_tokens, system=system,
              tools=[tool], messages=[{"role": "user", "content": user}])
    if tool_choice == "tool":
        kw["tool_choice"] = {"type": "tool", "name": tool["name"]}
    else:
        kw["tool_choice"] = {"type": "auto"}
    if temperature is not None:
        kw["temperature"] = temperature
    resp = client.messages.create(**kw)
    u = getattr(resp, "usage", None)
    usage = {k: (getattr(u, k, 0) or 0) for k in USAGE_KEYS}
    parsed, source = extract_result(getattr(resp, "content", []))
    raw = {"stop_reason": resp.stop_reason, "usage": usage, "content": _dump_content(resp),
           "extraction": source, "model": getattr(resp, "model", None), "ts": _now()}
    return parsed, raw


def diagnose(client: Any, problem_id: str, answer_text: str, mode: str = "with_codebook",
             model: Optional[str] = None, max_tokens: Optional[int] = None,
             temperature: Any = "default", tool_choice: Optional[str] = None) -> dict:
    """예외를 던지지 않는다. 실패해도 응답 원문과 함께 기록을 돌려준다."""
    assert mode in ("grade_only", "with_codebook")
    model = model or RV2_MODEL
    max_tokens = max_tokens or RV2_MAX_TOKENS
    # 다른 모델을 지정하면 그 모델의 기본값을 쓴다
    md = ({"tool_choice": RV2_TOOL_CHOICE, "temperature": RV2_TEMPERATURE} if model == RV2_MODEL
          else model_defaults(model))
    temperature = md["temperature"] if temperature == "default" else temperature
    tool_choice = tool_choice or md["tool_choice"]
    with_codes = mode == "with_codebook"
    mats = rv2_codebook.get()

    built = p_rv2.build_prompt(mats, problem_id, mode)
    tool = p_rv2.tool_schema(mode)
    user = built["user_template"].replace("{STUDENT_ANSWER}", answer_text)
    criteria_nos = sorted({n for n in (_to_int(r.get("line_no")) for r in rv2_codebook.lines_for(problem_id))
                           if n is not None})

    rec = {
        "problem_id": problem_id, "mode": mode, "model": model,
        "prompt_version": built["version"], "grader_version": GRADER_VERSION, "git_commit": code_commit(),
        "codebook_version": mats.get("codebook_version"),
        "xlsx_sha8": mats.get("xlsx_sha8"), "allowed_codes": built["allowed_codes"],
        "answer_text": answer_text, "max_tokens": max_tokens, "temperature": temperature,
        "ts": _now(), "raw_responses": [], "usage": {k: 0 for k in USAGE_KEYS},
        "n_calls": 0, "stop_reasons": [], "result": None, "validation_issues": [], "error": None,
        "tool_choice": tool_choice,
        "response_models": [],     # 실제로 응답한 모델
        "extraction": [],
        "first_issues": [],
    }

    def _one(u: str) -> Tuple[Optional[dict], Optional[str]]:
        parsed, raw = _call(client, model, built["system"], u, tool, max_tokens, temperature,
                            tool_choice=tool_choice)
        rec["raw_responses"].append(raw)
        rec["n_calls"] += 1
        rec["stop_reasons"].append(raw["stop_reason"])
        rec["extraction"].append(raw["extraction"])
        rec["response_models"].append(raw.get("model"))
        for k in USAGE_KEYS:
            rec["usage"][k] += raw["usage"].get(k, 0)
        return parsed, raw["stop_reason"]

    def _check(parsed: Optional[dict], stop_reason: Optional[str]) -> Tuple[Optional[dict], list]:
        if parsed is None:
            return None, [f"결과 블록 없음 (stop_reason={stop_reason}) — 지정된 도구 형식(JSON)으로 출력할 것"]
        clean, s_issues = sanitize(parsed, mode)
        if not clean:
            return None, s_issues
        v_issues = validate(clean, answer_text, built["allowed_codes"], with_codes, criteria_nos)
        return clean, s_issues + v_issues

    try:
        clean, issues = _check(*_one(user))
        rec["first_issues"] = list(issues)
        if issues:
            retry_user = user + "\n\n[이전 출력의 문제점 — 수정하여 다시 출력]\n- " + "\n- ".join(issues)
            clean2, issues2 = _check(*_one(retry_user))
            if clean2 is not None:
                clean, issues = clean2, issues2
            elif clean is None:
                issues = issues2
        if clean is None:
            rec["error"] = "결과 블록 없음 (재시도 후에도): " + "; ".join(issues)
        if clean is not None and "other_code_candidates" in clean:
            # 코드를 비운 wrong 줄에 대한 문항 밖 코드만 남긴다. 재시도 사유로는 쓰지 않는다.
            uncoded = {_to_int(ln.get("no")) for ln in clean.get("lines") or []
                       if isinstance(ln, dict) and ln.get("judgment") == "wrong" and not ln.get("code")}
            clean["other_code_candidates"] = [c for c in clean["other_code_candidates"]
                                              if c["code"] not in built["allowed_codes"] and c.get("line") in uncoded]
        rec["result"] = clean
        rec["validation_issues"] = issues
    except Exception as e:
        rec["error"] = f"{type(e).__name__}: {e}"
    rec["cost_usd"] = usage_cost.record_cost(rec)
    return rec


def classify_outcome(rec: dict) -> Tuple[str, list]:
    """(outcome, review_sources). 위에 있는 것부터 본다.

      error          결과가 없음 (API 오류 등)
      not_attempted  백지
      unreadable     판독 불가
      review         검수 필요: 모델 기권, 재시도 뒤에도 남은 문제, 출력 잘림
      incomplete     미완 답안 (규칙 12)
      graded         채점 완료
    review_sources는 review로 간 이유(model, validation, max_tokens)다.
    """
    res = rec.get("result") or {}
    if rec.get("error") or not res:
        return "error", ["error"]
    st = res.get("input_status")
    if st in ("not_attempted", "unreadable"):
        return st, []
    sources = []
    if res.get("review_needed"):
        sources.append("model")
    if rec.get("validation_issues"):
        sources.append("validation")
    if "max_tokens" in (rec.get("stop_reasons") or []):
        sources.append("max_tokens")
    if sources:
        return "review", sources
    if res.get("response_complete") is False:
        return "incomplete", []
    return "graded", []


def to_server_steps(result: dict) -> list:
    """lines를 화면이 쓰는 steps 형식으로."""
    steps = []
    for ln in (result or {}).get("lines", []) or []:
        if not isinstance(ln, dict):
            continue
        dep = ln.get("depends_on")
        if isinstance(dep, list):
            dep = dep[0] if dep else None
        steps.append({
            "index": ln.get("no"),
            "text": ln.get("student_text", ""),
            "status": ln.get("judgment"),
            "explanation": ln.get("reason") or "",
            "depends_on_line_id": dep,
            "code": ln.get("code"),
            "quote": ln.get("quote"),
        })
    return steps
