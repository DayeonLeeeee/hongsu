# -*- coding: utf-8 -*-
"""코드북 엑셀 읽기 (RV2_XLSX)

코드북 내용은 전부 엑셀에서. 엑셀 바뀌면 재시작이나 reload()
field_additions.json은 엑셀 안 건드리고 위에 덧붙이는 현장용 (G1, 문항지 발문 등)
"""
import hashlib
import os
import re
from typing import Any, Dict, Optional

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
XLSX_PATH = os.environ.get("RV2_XLSX", os.path.join(BASE_DIR, "materials", "dataset_rv2.xlsx"))
ADDITIONS_PATH = os.environ.get("RV2_ADDITIONS", os.path.join(BASE_DIR, "materials", "field_additions.json"))
FIGURE_DIR = os.path.join(BASE_DIR, "hongsu", "static", "problems")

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
    # 00_README의 '코드북' 행에서
    if README_SHEET not in wb.sheetnames:
        return "unknown"
    for row in wb[README_SHEET].iter_rows(values_only=True):
        if row and _cell(row[0]).strip() == "코드북" and len(row) > 1:
            m = re.search(r"R-v\d+(?:\.\d+)?", _cell(row[1]))
            if m:
                return m.group(0)
    return "unknown"


def load(path: Optional[str] = None) -> dict:
    # 키트 materials.json이랑 같은 구조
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
    mats["xlsx_sha8"] = digest
    mats["xlsx_path"] = path
    _apply_additions(mats)
    return mats


def _apply_additions(mats: dict, path: Optional[str] = None) -> None:
    # 엑셀에 이미 있는 problem_id는 건너뜀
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
    # 코드북 R v3.2: 엑셀 버전 칸 대신
    if add.get("codebook_version"):
        mats["codebook_version"] = _cell(add["codebook_version"])
    # 엑셀에 있는 줄별 기준의 문장만 바꿈. 그 문장이 없으면(옛 자료) 그대로
    line_patched = []
    for pt in (add.get("line_patches") or {}).get("rows", []):
        for r in mats["line_judgment"]:
            if r.get("problem_id") == pt.get("problem_id") and str(r.get("line_no")) == str(pt.get("line_no")):
                for k, (old, new) in (pt.get("replace") or {}).items():
                    if k in r and old in (r[k] or ""):
                        r[k] = r[k].replace(old, _cell(new))
                        line_patched.append(f'{pt["problem_id"]}#{pt["line_no"]}')
    # 예: G1 들어가면 R4 '1차 보류' 지움
    patched = []
    for pt in (add.get("codebook_patches") or {}).get("r_codebook", []):
        for r in mats["r_codebook"]:
            if r.get("code") == pt.get("code"):
                hit = False
                for k, v in pt.items():
                    if k not in ("code", "replace") and k in r:
                        r[k] = _cell(v)
                        hit = True
                # 칸 전체 대신 문장만 바꿈. 그 문장이 없는 엑셀(옛 자료)이면 그대로
                for k, (old, new) in (pt.get("replace") or {}).items():
                    if k in r and old in (r[k] or ""):
                        r[k] = r[k].replace(old, _cell(new))
                        hit = True
                if hit:
                    patched.append(pt["code"])
    # 학생 화면은 항상 문항지 발문. 채점도 문항지 발문(코드북 R v3.2). RV2_STATEMENTS=excel이면 엑셀 발문(비교용)
    sheet = os.environ.get("RV2_STATEMENTS", "").strip().lower() != "excel"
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
            p["시간"] = _cell(row["시간"])   # 화면용
        if row.get("정답"):
            p["정답"] = _cell(row["정답"])   # 채점에도 씀 (교수님 회신으로 바뀐 주석)
        patched_ids.append(p["problem_id"])
    excluded = sorted(set((add.get("field_excluded") or {}).get("problems", [])))
    mats["field_excluded"] = excluded
    mats["additions"] = {"path": path, "sha8": hashlib.sha256(raw).hexdigest()[:8], "problems": sorted(ids),
                         "codebook_patched": patched, "line_patched": line_patched, "field_excluded": excluded,
                         "statement_patched": patched_ids if sheet else [],
                         "statement_display": patched_ids,
                         "patches_sha8": hashlib.sha256(json.dumps((add.get("problem_patches") or {}).get("rows", []),
                                                                   ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:8]}


def figures_for(problem_id: str) -> list:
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
    # image: 묶음 한 장, figures: 낱장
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


# 프롬프트랑 같은 규칙 쓰려고 prompts/rv2.py 거침
def problem(problem_id: str) -> dict:
    from prompts import rv2 as p_rv2
    return p_rv2._problem(get(), problem_id)


def has_problem(problem_id: str) -> bool:
    return any(p.get("problem_id") == problem_id for p in get()["problems"])


def lines_for(problem_id: str) -> list:
    from prompts import rv2 as p_rv2
    return p_rv2._lines_for(get(), problem_id)


def allowed_codes(problem_id: str) -> list:
    from prompts import rv2 as p_rv2
    return p_rv2.allowed_codes(get(), problem_id)


def problems_for_server_db() -> list:
    out = []
    for p in get()["problems"]:
        out.append({
            "id": p["problem_id"],
            "unit": "역함수",
            "type": "서술형",
            "title": f"역함수 {p.get('번호', '')}번 (난도 {p.get('난도', '')})",
            "statement": p.get("문항_문항지") or p.get("문항", ""),
            "table": p.get("표") or [],
            "given_steps": p.get("제시_풀이") or [],
            "time_label": p.get("시간", ""),
            "correct_answer": p.get("정답", ""),
            "required_reasoning": p.get("required_evidence", ""),
            "expected_errors": re.findall(r"R\d+", p.get("주_R코드", "")),
            "source": p.get("출처", ""),
            "codebook": get().get("codebook_version"),
            "concept_tags": ["역함수"],
            "chapter": "함수와 그래프",
            "score": 100,
            "rubric": [], "model_answer": "", "feedback_example": "", "grading_rules": "",
            "figure_slots": figures_for(p["problem_id"]),
            **_front_figures(p["problem_id"]),
            # 뺀 문항도 지우진 않음
            "field_use": p["problem_id"] not in get().get("field_excluded", []),
        })
    return out
