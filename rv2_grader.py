# coding: utf-8
"""채점 1건: 모델 호출 -> 정리 -> 검증, 걸리면 사유 붙여서 1번 재시도

판단은 모델, 검증은 코드.

RV2_MODEL        기본 claude-opus-5-5
RV2_MAX_TOKENS   기본 8000 (2000은 thinking 모델이 잘림)
RV2_TEMPERATURE  비우면 모델별 기본, none이면 안 보냄
RV2_TOOL_CHOICE  tool(강제) / auto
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

# opus 5.5는 도구 강제랑 temperature를 안 받음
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

# 정제/검증/재시도 로직 바꾸면 올리기 (CHANGELOG.md)
GRADER_VERSION = "rv2-grader-1.9"

USAGE_KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


_COMMIT: Optional[str] = None
_COMMIT_DONE = False


def code_commit() -> Optional[str]:
    # 커밋 안 한 수정이 있으면 +dirty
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
    return re.sub(r"\s+", "", s or "")


def _to_int(v: Any) -> Optional[int]:
    # '5', '⑤', '기준5' -> 5
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):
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
    # 모델이 빼먹은 값은 None으로 (추정 X)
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


# 코드 칸에서 '없음'으로 볼 값
_NULL_WORDS = {"", "null", "none", "nil", "n/a", "na", "-", "없음", "해당없음", "해당 없음"}
# quote, reason은 학생이 진짜 '없음'이라고 썼을 수도 있어서 최소한만
_TEXT_NULL_WORDS = {"", "null", "none"}
_JUDGMENTS = {"ok", "wrong", "depends"}
_J_LEVELS = {"J0", "J1", "J2"}
_INPUT_STATUS = {"confirmed", "not_attempted", "unreadable"}


def _to_bool(v: Any) -> Optional[bool]:
    if isinstance(v, bool):
        return v
    if isinstance(v, int) and v in (0, 1):
        return bool(v)
    if isinstance(v, str):
        return {"true": True, "false": False, "yes": True, "no": False,
                "1": True, "0": False}.get(v.strip().lower())
    return None


def _to_null_or_str(v: Any, null_words: set = _NULL_WORDS) -> Optional[str]:
    if v is None:
        return None
    s = str(v)
    return None if s.strip().lower() in null_words else s


def _maybe_json(v: Any) -> Any:
    # 문자열로 온 JSON 풀기
    if isinstance(v, str):
        s = v.strip()
        if s[:1] in "{[":
            try:
                return json.loads(s)
            except (json.JSONDecodeError, ValueError):
                pass
    return v


def _clean_line(ln: dict, pos: int, issues: list) -> dict:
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
    for k in ("matched_criterion", "violated_criterion", "error_criterion"):   # error_criterion은 옛 결과 호환
        if k in ln:
            out[k] = _to_int(ln.get(k))
    if "depends_on" in ln:
        dep = _maybe_json(ln.get("depends_on"))
        if isinstance(dep, list):
            out["depends_on"] = [n for n in (_to_int(x) for x in dep) if n is not None] or None
        else:
            out["depends_on"] = _to_int(dep) if dep is not None else None
    return out


def sanitize(parsed: Any, mode: str = "with_codebook") -> Tuple[Optional[dict], list]:
    """고칠 수 있는 건 고치고 나머지는 issues로 (diagnose가 재시도)"""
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
    # tool_use 먼저, 없으면 텍스트 속 JSON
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
    # 인용문이 원문에 있는지, 허용 코드인지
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
    # 미완 답안엔 R3 안 붙임 (규칙 12)
    if with_codes and parsed.get("response_complete") is False and parsed.get("main_error_code") == "R3":
        issues.append("미완 답안(response_complete=false)에 R3를 붙임 — 미완 답안은 R3 대신 코드 없이 미완으로 기록할 것")
    if criteria_nos:
        bad = [n for n in (parsed.get("missing_criteria") or []) if n not in criteria_nos]
        if bad:
            issues.append(f"missing_criteria에 기준 판정표에 없는 번호: {bad} (가능: {criteria_nos})")
    return issues


def steps_to_answer_text(steps: list) -> str:
    # 줄 번호 = 단계 번호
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
    # 예외 안 던짐. 실패해도 원문이랑 같이 기록 반환
    assert mode in ("grade_only", "with_codebook")
    model = model or RV2_MODEL
    max_tokens = max_tokens or RV2_MAX_TOKENS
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
        "response_models": [],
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
            # 코드 비운 wrong 줄 것만 남김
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
    """error > not_attempted > unreadable > review > incomplete > graded

    review: 모델 기권, 재시도 후에도 남은 문제, 출력 잘림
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
    # 화면은 steps 형식을 씀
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
