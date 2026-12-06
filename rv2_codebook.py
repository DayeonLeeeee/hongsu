# -*- coding: utf-8 -*-
"""
rv2_codebook.py — R 코드북 자료(오세준 교수님 엑셀)를 서버 시작 시 직접 읽는다.

hongsu-rv2-1.2: codebook_version을 하드코딩("R-v2")하지 않고 엑셀 00_README의 '코드북' 행에서 읽는다
                (R-v3 엑셀을 넣으면 기록에도 R-v3가 남는다).

원칙 (README 이식 규칙 1·2):
  - 코드북·문항·줄별 기준판정·판정규칙은 전부 엑셀에서 읽는다. 서버 코드에 하드코딩하지 않는다.
  - 엑셀이 바뀌면 서버 재시작(또는 reload())만 하면 된다. R12·R13 확장도 엑셀만 바꾸면 됨.
  - 문항별 허용 코드 = 01시트 주_R코드 + 06시트 wrong일_때에 등장하는 코드 (키트 allowed_codes()와 동일).

엑셀 경로: 환경변수 RV2_XLSX (기본 materials/dataset_rv2.xlsx)

현장 추가 문항 (2026-12): materials/field_additions.json (환경변수 RV2_ADDITIONS, 빈 값이면 끔)
  - 교수님 엑셀은 고치지 않고, 읽은 뒤 문항(01)과 기준 판정(06)을 덧붙인다. 엑셀에 같은 problem_id가 있으면 엑셀이 우선.
  - 지금은 수업안(12/1)의 신설 문항 INV-R-G1. 그림 자리(figures)는 파일이 오면 hongsu/static/problems/에 넣는다.
"""
import hashlib
import os
import re
from typing import Any, Dict, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
XLSX_PATH = os.environ.get("RV2_XLSX", os.path.join(BASE_DIR, "materials", "dataset_rv2.xlsx"))
ADDITIONS_PATH = os.environ.get("RV2_ADDITIONS", os.path.join(BASE_DIR, "materials", "field_additions.json"))
FIGURE_DIR = os.path.join(BASE_DIR, "hongsu", "static", "problems")   # /static/problems/<file>

SHEETS = {
    "problems": "01_PROBLEMS",
    "r_codebook": "02_R_CODEBOOK",
    "j_codebook": "02b_J_CODEBOOK",
    "input_status": "02c_INPUT_STATUS",
    "line_judgment": "06_LINE_JUDGMENT",
    "prompt_rules": "09_PROMPT_RULES",
}

README_SHEET = "00_README"

_mats = None


def _cell(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v)


def _read_sheet(wb: Any, name: str) -> list:
    ws = wb[name]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    header = [_cell(h) for h in rows[0]]
    out = []
    for r in rows[1:]:
        if r is None or all(c is None for c in r):
            continue
        out.append({header[i]: _cell(r[i]) if i < len(r) else "" for i in range(len(header)) if header[i]})
    return out


def _codebook_version(wb: Any) -> str:
    """00_README 시트의 '코드북' 행(예: 'R-v3 · 내용 오류 R1–R11 …')에서 버전 문자열을 뽑는다."""
    if README_SHEET not in wb.sheetnames:
        return "unknown"
    for row in wb[README_SHEET].iter_rows(values_only=True):
        if row and _cell(row[0]).strip() == "코드북" and len(row) > 1:
            m = re.search(r"R-v\d+(?:\.\d+)?", _cell(row[1]))   # R-v3, R-v3.1
            if m:
                return m.group(0)
    return "unknown"


def load(path: Optional[str] = None) -> dict:
    """엑셀을 읽어 키트 materials.json과 같은 구조의 dict를 만든다."""
    import openpyxl
    path = path or XLSX_PATH
    with open(path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()[:8]
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    missing = [s for s in SHEETS.values() if s not in wb.sheetnames]
    if missing:
        raise ValueError(f"엑셀에 필요한 시트가 없음: {missing}")
    mats: Dict[str, Any] = {key: _read_sheet(wb, sheet) for key, sheet in SHEETS.items()}
    mats["codebook_version"] = _codebook_version(wb)
    wb.close()
    mats["xlsx_sha8"] = digest          # 재현성: 어떤 엑셀로 채점했는지
    mats["xlsx_path"] = path
    _apply_additions(mats)
    return mats


def _apply_additions(mats: dict, path: Optional[str] = None) -> None:
    """현장 추가 문항을 덧붙인다. 엑셀에 이미 있는 problem_id는 건너뛴다."""
    import json
    path = ADDITIONS_PATH if path is None else path
    mats["figures"] = {}
    mats["field_excluded"] = []
    mats["additions"] = None
    if not path or not os.path.exists(path):
        return
    with open(path, "rb") as f:
        raw = f.read()
    add = json.loads(raw.decode("utf-8"))
    have = {p["problem_id"] for p in mats["problems"]}
    new = [p for p in add.get("problems", []) if p.get("problem_id") and p["problem_id"] not in have]
    ids = {p["problem_id"] for p in new}
    mats["problems"] = mats["problems"] + [{k: _cell(v) for k, v in p.items()} for p in new]
    mats["line_judgment"] = mats["line_judgment"] + [{k: _cell(v) for k, v in r.items()}
                                                     for r in add.get("line_judgment", []) if r.get("problem_id") in ids]
    mats["figures"] = {pid: fig for pid, fig in (add.get("figures") or {}).items() if pid in ids}
    # 코드북 칸 바꾸기 (수업안: G1이 들어가면 R4의 '1차 보류' 표시를 지운다). 엑셀에 있는 코드의 칸만 바꾼다.
    patched = []
    for pt in (add.get("codebook_patches") or {}).get("r_codebook", []):
        for r in mats["r_codebook"]:
            if r.get("code") == pt.get("code"):
                for k, v in pt.items():
                    if k != "code" and k in r:
                        r[k] = _cell(v)
                patched.append(pt["code"])
    # 발문 (12/6 교수님 학생 문항지): 학생 화면은 늘 문항지 발문(문항_문항지·표·제시_풀이).
    # 채점 프롬프트의 '문항'은 기본이 엑셀 발문 그대로(확인을 마친 프롬프트). RV2_STATEMENTS=sheet 일 때만 문항지 발문으로
    # (실험 비교용: experiments/run.py v31 --statements sheet). 교수님 확인 전에는 서버에서 켜지 않는다.
    sheet = os.environ.get("RV2_STATEMENTS", "").strip().lower() == "sheet"
    patched_ids = []
    by_id = {p["problem_id"]: p for p in mats["problems"]}
    for row in (add.get("problem_patches") or {}).get("rows", []):
        p = by_id.get(row.get("problem_id"))
        if not p:
            continue
        if row.get("문항"):
            p["문항_문항지"] = _cell(row["문항"])
            if sheet:
                p.setdefault("문항_원본", p.get("문항", ""))
                p["문항"] = p["문항_문항지"]
        if row.get("표"):
            p["표"] = [[_cell(c) for c in r] for r in row["표"]]
        if row.get("제시_풀이"):
            p["제시_풀이"] = [_cell(x) for x in row["제시_풀이"]]
        if row.get("시간"):
            p["시간"] = _cell(row["시간"])   # 문항지 [3분] 표기 — 학생 화면에만, 채점 프롬프트에는 쓰지 않음
        patched_ids.append(p["problem_id"])
    excluded = sorted(set((add.get("field_excluded") or {}).get("problems", [])))
    mats["field_excluded"] = excluded
    mats["additions"] = {"path": path, "sha8": hashlib.sha256(raw).hexdigest()[:8], "problems": sorted(ids),
                         "codebook_patched": patched, "field_excluded": excluded,
                         "statement_patched": patched_ids if sheet else [],   # 채점 프롬프트 발문을 바꾼 문항(sheet일 때만)
                         "statement_display": patched_ids,                    # 학생 화면 발문을 문항지로 바꾼 문항
                         "patches_sha8": hashlib.sha256(json.dumps((add.get("problem_patches") or {}).get("rows", []),
                                                                   ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:8]}


def figures_for(problem_id: str) -> list:
    """문항 그림 자리. 파일이 hongsu/static/problems/에 있으면 url을 채우고, 없으면 None(자리만)."""
    fig = get().get("figures", {}).get(problem_id)
    if not fig:
        return []
    out = []
    for it in fig.get("items", []):
        exists = os.path.exists(os.path.join(FIGURE_DIR, it["file"]))
        out.append({"label": it.get("label", ""), "file": it["file"], "description": it.get("description", ""),
                    "url": f"/static/problems/{it['file']}" if exists else None})
    return out


def figure_view(problem_id: str) -> dict:
    """학생 화면용 그림. 파일이 있는 것만 url로 준다.
    image: 묶음 한 장(교과서 2×2, 기호 포함), figures: 낱장 [{label, url}], source: 그림 아래 출처 문구."""
    fig = get().get("figures", {}).get(problem_id)
    if not fig:
        return {"image": None, "figures": [], "source": ""}
    all_file = fig.get("all")
    image = f"/static/problems/{all_file}" if all_file and os.path.exists(os.path.join(FIGURE_DIR, all_file)) else None
    items = [{"label": f["label"], "url": f["url"]} for f in figures_for(problem_id) if f["url"]]
    return {"image": image, "figures": items, "source": fig.get("source", "") if (image or items) else ""}


def _front_figures(problem_id: str) -> dict:
    v = figure_view(problem_id)
    out = {}
    if v["image"]:
        out["figure_image"] = v["image"]
    if v["figures"]:
        out["figures"] = v["figures"]
    if v["source"]:
        out["figure_source"] = v["source"]
    return out


def get() -> dict:
    global _mats
    if _mats is None:
        _mats = load()
    return _mats


def reload() -> dict:
    global _mats
    _mats = load()
    return _mats


# 문항·기준표 조회는 prompts/rv2.py의 함수 하나로 (프롬프트와 서버가 같은 규칙을 쓰도록)
def problem(problem_id: str) -> dict:
    from prompts import rv2 as p_rv2
    return p_rv2._problem(get(), problem_id)


def has_problem(problem_id: str) -> bool:
    return any(p.get("problem_id") == problem_id for p in get()["problems"])


def lines_for(problem_id: str) -> list:
    from prompts import rv2 as p_rv2
    return p_rv2._lines_for(get(), problem_id)


def allowed_codes(problem_id: str) -> list:
    """키트 prompt_builder.allowed_codes()와 동일."""
    from prompts import rv2 as p_rv2
    return p_rv2.allowed_codes(get(), problem_id)


def problems_for_server_db() -> list:
    """서버 _problems_db 형식으로 변환 (기존 Q01~Q10 하드코딩을 대체)."""
    out = []
    for p in get()["problems"]:
        out.append({
            "id": p["problem_id"],
            "unit": "역함수",
            "type": "서술형",
            "title": f"역함수 {p.get('번호', '')}번 (난도 {p.get('난도', '')})",
            "statement": p.get("문항_문항지") or p.get("문항", ""),   # 학생 화면: 12/6 문항지 발문
            # 12/6 문항지: 함숫값 표(행 목록)와 제시된 학생 풀이(①~⑥). 없으면 빈 값
            "table": p.get("표") or [],
            "given_steps": p.get("제시_풀이") or [],
            "time_label": p.get("시간", ""),   # 12/6 문항지: 발문 끝 [3분]
            "correct_answer": p.get("정답", ""),
            "required_reasoning": p.get("required_evidence", ""),
            "expected_errors": re.findall(r"R\d+", p.get("주_R코드", "")),
            "source": p.get("출처", ""),
            "codebook": get().get("codebook_version"),
            "concept_tags": ["역함수"],
            "chapter": "함수와 그래프",
            "score": 100,
            "rubric": [], "model_answer": "", "feedback_example": "", "grading_rules": "",
            # 그림 자리(관리용: 파일 이름·설명·url). 학생 화면용은 아래 figure_image / figures / figure_source.
            "figure_slots": figures_for(p["problem_id"]),
            **_front_figures(p["problem_id"]),
            # 수업안: 이번 현장 적용에서 뺀 문항은 지우지 않고 '쓰지 않음'으로 표시 (화면 순서는 student.html LESSON_SEQUENCE)
            "field_use": p["problem_id"] not in get().get("field_excluded", []),
        })
    return out
