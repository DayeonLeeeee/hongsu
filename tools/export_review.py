# coding: utf-8
"""
현장 기록 → 검수용 엑셀. 수업이 끝난 뒤 사람이 라벨을 붙일 때 쓴다.

  python tools/export_review.py            (또는 검수엑셀_내보내기.bat 더블클릭)

DB 주소는 환경변수 DATABASE_URL에서 읽고, 없으면 물어본다(화면에 보이지 않음, 파일에 남기지 않음).
DB는 읽기만 한다.

만드는 파일: field_data/검수_YYMMDD_HHMM.xlsx  (학생 풀이가 들어 있으므로 저장소에 올리지 않는다: .gitignore)
  시트 '답안'    채점 1건 = 1행. [모델] 열은 gradings 그대로, [사람] 열은 빈칸.
  시트 '틀린줄'  모델이 wrong으로 판정한 줄 = 1행. 모델 코드가 빈 줄은 '목록 밖 후보'.
                 [사람] 코드, 목록 밖(O/X)을 채운다 (사람이 붙이는 코드는 모델 출력과 다른 칸에 둔다).
  시트 '채점없음' 제출은 했는데 채점 행이 없는 시도(채점 실패 등). 학생 풀이는 lines_edited에서 가져온다.
  시트 '이미지'  DB에 저장된 손글씨 원본 이미지 전부. 파일은 엑셀 옆 폴더 검수_YYMMDD_HHMM_이미지/에 저장되고
                 답안, 채점없음 시트의 '원본 이미지' 칸을 누르면 그 시도에서 제출에 쓴 사진이 열린다.
  시트 '기준'    문항별 기준 번호와 기준 풀이 (코드북 엑셀 materials/dataset_rv31.xlsx에서 읽음)
  시트 '코드'    R 코드 이름과 정의
  시트 '안내'    채우는 법.
"""
import datetime
import getpass
import hashlib
import re
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "field_data")

# 화면 번호와 problem_id. student.html의 LESSON_SEQUENCE와 같다
ORDER = ["INV-R-01", "INV-R-04", "INV-R-03", "INV-R-06", "INV-R-07",
         "INV-R-02", "INV-R-05", "INV-R-G1", "INV-R-09", "INV-R-10"]

ANS_HEAD = ["연구 ID", "화면 번호", "problem_id", "시도", "answer_id", "채점 시각", "학생 풀이", "원본 이미지",
            "[모델] 주 코드", "[모델] 복수 코드 후보", "[모델] 첫 오류 학생 줄", "[모델] 첫 오류 기준",
            "[모델] 첫 오류 기준 내용", "[모델] J", "[모델] J 근거",
            "[모델] 검토 요청", "[모델] 검토 이유", "[모델] 결과 구분", "힌트 한 번 더 누름",
            "[사람] 주 코드", "[사람] 첫 오류 기준", "[사람] J", "[사람] 모델과 같음(O/X)", "[사람] 메모", "[사람] 라벨 붙인 사람"]
NOGR_HEAD = ["연구 ID", "화면 번호", "problem_id", "시도", "제출 시각(태블릿)", "학생 풀이(제출한 줄)", "원본 이미지",
             "[사람] 주 코드", "[사람] 첫 오류 기준", "[사람] J", "[사람] 메모"]
CRIT_HEAD = ["화면 번호", "problem_id", "기준 번호", "기준 풀이", "wrong일 때"]
CODE_HEAD = ["코드", "이름", "정의", "포함", "제외"]
IMG_HEAD = ["연구 ID", "화면 번호", "problem_id", "시도", "저장 시각", "파일", "지문 확인", "제출에 쓰임", "ocr_id"]
LINE_HEAD = ["연구 ID", "화면 번호", "problem_id", "시도", "answer_id", "학생 줄 번호", "학생 줄",
             "[모델] 코드", "[모델] 맞춘 기준", "[모델] 어긴 기준", "[모델] 기준 내용", "[모델] 이유", "목록 밖 후보",
             "[사람] 코드", "[사람] 목록 밖(O/X)", "[사람] 메모"]


def codebook():
    """코드북 엑셀에서 기준, 코드 설명을 읽음. 실패해도 내보내기는 계속 (빈 시트)."""
    os.environ.setdefault("RV2_XLSX", os.path.join(ROOT, "materials", "dataset_rv31.xlsx"))
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    try:
        import rv2_codebook as cb
        m = cb.get()
        crit = {}
        for p in ORDER:
            for l in cb.lines_for(p):
                crit[(p, str(l.get("line_no")))] = l
        codes = {r.get("code"): r for r in m.get("r_codebook", []) if r.get("code")}
        return {"crit": crit, "codes": codes, "sha8": m.get("xlsx_sha8"), "version": m.get("codebook_version")}
    except Exception as e:
        print(f"코드북을 읽지 못해 기준, 코드 설명 없이 만듭니다: {type(e).__name__}: {e}")
        return {"crit": {}, "codes": {}, "sha8": None, "version": None}


def crit_text(cb, pid, no):
    if no in (None, "", "없음"):
        return ""
    l = cb["crit"].get((pid, str(no)))
    return (l or {}).get("기준_풀이", "") or ""


def candidates_text(v):
    v = _lines(v)
    out = []
    for c in v:
        if isinstance(c, dict) and c.get("code"):
            line = f"({c['line']}줄)" if c.get("line") not in (None, "") else ""
            out.append(f"{c['code']}{line}" + (f": {c['reason']}" if c.get("reason") else ""))
    return "\n".join(out)


def db_url():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        url = getpass.getpass("DB 주소(DATABASE_URL, Railway의 DATABASE_PUBLIC_URL)를 붙여 넣고 Enter (화면에 보이지 않음): ").strip()
    if not url:
        sys.exit("DB 주소가 없어 멈춥니다.")
    return url


def fetch(url):
    import psycopg
    with psycopg.connect(url, connect_timeout=15) as con:
        con.read_only = True
        cur = con.cursor()
        cur.execute("SELECT DISTINCT ON (answer_id) answer_id, student_id, problem_id, attempt, created_at, "
                    "answer_text, lines, main_error_code, justification_level, justification_reason, "
                    "review_needed, review_reason, outcome, code_candidates, xlsx_sha8 "
                    "FROM gradings WHERE answer_id IS NOT NULL ORDER BY answer_id, created_at")
        cols = [d.name for d in cur.description]
        grades = [dict(zip(cols, r)) for r in cur.fetchall()]
        cur.execute("SELECT DISTINCT student_id, problem_id, attempt FROM lesson_events WHERE event = 'hint_used'")
        hints = {(s, p, a) for s, p, a in cur.fetchall()}
        # 채점 행이 없는 제출(채점 실패 등): 학생 답안은 lines_edited에 남아 있다. 시도마다 마지막 제출만.
        cur.execute("SELECT DISTINCT ON (student_id, problem_id, attempt) student_id, problem_id, attempt, "
                    "client_ts, payload->'submitted' FROM lesson_events WHERE event = 'lines_edited' "
                    "ORDER BY student_id, problem_id, attempt, client_ts DESC")
        subs = cur.fetchall()
        # 제출에 쓴 사진: 시도마다 마지막 lines_edited의 ocr_id
        cur.execute("SELECT DISTINCT ON (student_id, problem_id, attempt) student_id, problem_id, attempt, "
                    "payload->>'ocr_id' FROM lesson_events WHERE event = 'lines_edited' AND payload->>'ocr_id' IS NOT NULL "
                    "ORDER BY student_id, problem_id, attempt, client_ts DESC")
        used = {(s_, p_, a_): o for s_, p_, a_, o in cur.fetchall()}
        cur.execute("SELECT ocr_id, student_id, problem_id, attempt, mime_type, image, image_sha256, created_at "
                    "FROM ocr_images WHERE image IS NOT NULL ORDER BY created_at")
        images = cur.fetchall()
        # 임시 번호(T-...)로 수업한 학생은 student_ids를 보고 서버 번호(S...)로 바꿔 읽는다
        cur.execute("SELECT to_regclass('student_ids')")
        idmap = {}
        if cur.fetchone()[0]:
            cur.execute("SELECT temp_id, student_id FROM student_ids WHERE offline AND student_id IS NOT NULL")
            idmap = dict(cur.fetchall())
    m = lambda sid: idmap.get(sid, sid)
    for g in grades:
        g["student_id"] = m(g["student_id"])
    hints = {(m(s_), p_, a_) for s_, p_, a_ in hints}
    subs = [(m(r[0]),) + tuple(r[1:]) for r in subs]
    used = {(m(s_), p_, a_): o for (s_, p_, a_), o in used.items()}
    images = [(r[0], m(r[1])) + tuple(r[2:]) for r in images]
    graded = {(g["student_id"], g["problem_id"], g["attempt"]) for g in grades}
    nogr = [r for r in subs if (r[0], r[1], r[2]) not in graded]
    return grades, hints, nogr, used, images


EXT = {"image/png": ".png", "image/jpeg": ".jpg", "image/jpg": ".jpg", "image/webp": ".webp"}


def save_images(images, used, folder):
    """이미지를 파일로 저장. 반환: (이미지 시트 행, {(학생, 문항, 시도): 상대 경로})."""
    os.makedirs(folder, exist_ok=True)
    base = os.path.basename(folder)
    rows_, by_try, used_ids = [], {}, set(used.values())
    for ocr_id, sid, pid, att, mime, img, sha, ts in images:
        data = bytes(img)
        no = ORDER.index(pid) + 1 if pid in ORDER else 0
        safe = re.sub(r"[^0-9A-Za-z가-힣_-]", "_", str(sid or "noid"))
        name = f"{safe}_{no:02d}_{pid or 'none'}_{att or 0}차_{(ocr_id or '')[:8]}{EXT.get((mime or '').lower(), '.bin')}"
        with open(os.path.join(folder, name), "wb") as f:
            f.write(data)
        ok = (hashlib.sha256(data).hexdigest() == sha) if sha else None
        rel = base + "/" + name
        key = (sid, pid, att)
        if ocr_id == used.get(key) or (key not in by_try and key not in used):
            by_try[key] = rel   # 제출에 쓴 사진. 기록이 없으면 그 시도의 마지막 사진
        rows_.append([sid, no or "", pid, att, ts.strftime("%Y-%m-%d %H:%M:%S") if ts else "", rel,
                      {True: "맞음", False: "다름(확인 필요)", None: "지문 없음"}[ok],
                      "예" if ocr_id in used_ids else "", ocr_id])
    return rows_, by_try


def _lines(v):
    if isinstance(v, str):
        try:
            v = json.loads(v)
        except ValueError:
            return []
    return v if isinstance(v, list) else []


def rows(grades, hints, imgs, cb):
    def key(g):
        p = g["problem_id"] or ""
        return (g["student_id"] or "", ORDER.index(p) if p in ORDER else 99, g["attempt"] or 0, g["created_at"])
    ans, lines = [], []
    for g in sorted(grades, key=key):
        pid = g["problem_id"] or ""
        no = ORDER.index(pid) + 1 if pid in ORDER else ""
        att = g["attempt"]
        head = [g["student_id"], no, pid, att, g["answer_id"]]
        wrong = [l for l in _lines(g["lines"]) if isinstance(l, dict) and l.get("judgment") == "wrong"]
        first = wrong[0] if wrong else {}
        crit = first.get("violated_criterion") if first.get("violated_criterion") is not None else first.get("matched_criterion")
        ts = g["created_at"]
        ans.append(head[:5] + [ts.strftime("%Y-%m-%d %H:%M") if ts else "", g["answer_text"] or "",
                   imgs.get((g["student_id"], pid, att), ""),
                   g["main_error_code"] or "없음", candidates_text(g.get("code_candidates")),
                   first.get("no", "없음") if wrong else "없음",
                   crit if crit is not None else ("없음" if not wrong else ""), crit_text(cb, pid, crit),
                   g["justification_level"] or "", g["justification_reason"] or "",
                   "예" if g["review_needed"] else "", g["review_reason"] or "", g["outcome"] or "",
                   "예" if (g["student_id"], pid, att) in hints else ""] + [""] * 6)
        for l in wrong:
            lines.append(head + [l.get("no", ""), l.get("student_text", ""), l.get("code") or "",
                                 l.get("matched_criterion", ""), l.get("violated_criterion", ""),
                                 crit_text(cb, pid, l.get("violated_criterion") if l.get("violated_criterion") not in (None, "") else l.get("matched_criterion")),
                                 l.get("reason", ""),
                                 "예" if not l.get("code") else ""] + [""] * 3)
    return ans, lines


GUIDE = [
    "이 파일은 수업 뒤 검수용입니다. [모델] 열은 고치지 말고 [사람] 열만 채웁니다.",
    "답안 시트: 채점 1건(학생·문항·시도)마다 한 줄. [사람] 주 코드(R1~R11 또는 없음), 첫 오류 기준(기준표 번호), J(J0·J1·J2).",
    "  '첫 오류 기준'은 기준표 번호입니다(12/4 결정). 학생 답안의 줄 번호가 아닙니다. 모델 쪽은 두 가지를 모두 보여 줍니다.",
    "틀린줄 시트: 모델이 wrong으로 본 줄마다 한 줄. 모델 코드가 비어 있으면 '목록 밖 후보'에 '예'.",
    "  그 줄에 사람이 코드를 붙이고, 문항 코드 목록 밖이면 [사람] 목록 밖에 O (12/6 교수님: 목록 밖 오류를 따로 세기).",
    "원본 이미지: 칸을 누르면 그 시도에서 학생이 제출한 손글씨 사진이 열립니다(엑셀과 '_이미지' 폴더를 같은 곳에 두세요).",
    "이미지 시트: 저장된 사진 전부. '제출에 쓰임'이 비어 있으면 다시 찍었거나 제출 전에 버린 사진입니다. 지문 확인이 '다름'이면 알려 주세요.",
    "채점없음 시트: 제출했지만 AI 채점이 남지 않은 시도. 학생 풀이를 보고 사람이 라벨을 붙입니다.",
    "힌트 한 번 더 누름: 그 시도에서 학생이 2차 질문을 열었는지(lesson_events의 hint_used).",
    "[모델] 복수 코드 후보: 모델이 주 코드 외에 함께 고려한 코드와 그 줄, 이유. '기준 내용'은 기준 시트의 기준 풀이입니다.",
    "기준 시트: 문항별 기준 번호와 기준 풀이. 코드 시트: R 코드 이름과 정의, 포함, 제외.",
    "학생 풀이가 들어 있으니 저장소·메신저에 올리지 마세요.",
]


def write(path, ans, lines, nogr, imgrows, cb):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, Side
    f, b = Font(name="Arial", size=10), Font(name="Arial", size=10, bold=True)
    s = Side(style="thin", color="000000")
    bd, wrap = Border(left=s, right=s, top=s, bottom=s), Alignment(wrap_text=True, vertical="top")
    wb = Workbook()

    def sheet(ws, head, data, widths):
        ws.append(head)
        for r in data:
            ws.append(r)
        for row in ws.iter_rows():
            for c in row:
                c.font, c.border, c.alignment = (b if c.row == 1 else f), bd, wrap
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = w
        ws.freeze_panes = "F2"
    ws = wb.active
    ws.title = "답안"
    sheet(ws, ANS_HEAD, ans, [10, 6, 10, 5, 14, 15, 40, 30, 9, 30, 9, 9, 30, 6, 30, 7, 30, 10, 8, 9, 9, 6, 9, 20, 10])
    sheet(wb.create_sheet("틀린줄"), LINE_HEAD, lines, [10, 6, 10, 5, 14, 7, 35, 8, 8, 8, 30, 35, 8, 9, 9, 20])
    sheet(wb.create_sheet("채점없음"), NOGR_HEAD, nogr, [10, 6, 10, 5, 20, 50, 30, 9, 9, 6, 20])
    sheet(wb.create_sheet("이미지"), IMG_HEAD, imgrows, [10, 6, 10, 5, 18, 45, 12, 10, 34])
    link = Font(name="Arial", size=10, color="0563C1", underline="single")
    for name, col in (("답안", 8), ("채점없음", 7), ("이미지", 6)):
        ws_ = wb[name]
        for r in range(2, ws_.max_row + 1):
            c = ws_.cell(r, col)
            if c.value:
                c.hyperlink = str(c.value)
                c.font = link
    crow = [[ORDER.index(p) + 1, p, l.get("line_no", ""), l.get("기준_풀이", ""), l.get("wrong일_때", "")]
            for (p, _), l in cb["crit"].items()]
    sheet(wb.create_sheet("기준"), CRIT_HEAD, crow, [6, 10, 8, 50, 40])
    wb["기준"].freeze_panes = "C2"
    krow = [[k, r.get("name", ""), r.get("definition", ""), r.get("include", ""), r.get("exclude", "")]
            for k, r in sorted(cb["codes"].items(), key=lambda x: int(re.sub(r"\D", "", x[0]) or 0))]
    sheet(wb.create_sheet("코드"), CODE_HEAD, krow, [6, 25, 50, 50, 40])
    wb["코드"].freeze_panes = "B2"
    g = wb.create_sheet("안내")
    for t in GUIDE:
        g.append([t])
        g.cell(g.max_row, 1).font = f
    g.column_dimensions["A"].width = 110
    wb.save(path)


def main():
    grades, hints, subs, used, images = fetch(db_url())
    os.makedirs(OUT, exist_ok=True)
    stem = "검수_" + datetime.datetime.now().strftime("%y%m%d_%H%M")
    imgrows, imgs = save_images(images, used, os.path.join(OUT, stem + "_이미지"))
    cb = codebook()
    ans, lines = rows(grades, hints, imgs, cb)
    nogr = [[s, ORDER.index(p) + 1 if p in ORDER else "", p, a, ts.strftime("%Y-%m-%d %H:%M:%S") if hasattr(ts, "strftime") else (ts or ""),
             "\n".join(x if isinstance(x, str) else str(x) for x in (sub if isinstance(sub, list) else [])),
             imgs.get((s, p, a), "")] + [""] * 4
            for s, p, a, ts, sub in subs]
    path = os.path.join(OUT, stem + ".xlsx")
    write(path, ans, lines, nogr, imgrows, cb)
    used_sha = {g.get("xlsx_sha8") for g in grades if g.get("xlsx_sha8")}
    if cb["sha8"] and used_sha - {cb["sha8"]}:
        print(f"주의: 채점에 쓴 코드북({', '.join(sorted(used_sha))})과 기준 시트의 코드북({cb['sha8']})이 다릅니다.")
    bad = sum(1 for r in imgrows if r[6].startswith("다름"))
    print(f"채점 {len(ans)}건, 틀린 줄 {len(lines)}개, 채점 없는 제출 {len(nogr)}건, 이미지 {len(imgrows)}장"
          + (f" (지문 다름 {bad}장)" if bad else "") + f" → {os.path.relpath(path, ROOT)}")


if __name__ == "__main__":
    main()
