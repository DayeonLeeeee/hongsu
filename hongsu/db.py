# coding: utf-8
"""PostgreSQL 저장 (Railway Postgres 등). 환경변수 DATABASE_URL이 있으면 Supabase 대신 여기에 저장한다.

- 테이블이 없으면 처음 쓸 때 만든다 (CREATE TABLE IF NOT EXISTS). 컬럼이 늘면 ADD COLUMN IF NOT EXISTS로 맞춘다.
  → Railway에서 SQL을 따로 실행할 필요가 없다.
- 저장할 때마다 새로 연결한다 (요청 수가 적고, DB 재시작·연결 끊김에 강하다).
"""
import threading
from typing import Any

from hongsu.config import DATABASE_URL
from hongsu.logging_setup import log

# rv2_gradings 컬럼 → 타입. sql/schema_hongsu_field.sql과 같다.
RV2_COLUMNS = {
    "answer_id": "text", "problem_id": "text", "student_id": "text", "attempt_count": "integer",
    "mode": "text", "input_status": "text", "answer_text": "text",
    "lines": "jsonb", "main_error_code": "text", "justification_level": "text",
    "math_result_correct": "boolean", "review_needed": "boolean", "review_reason": "text",
    "response_complete": "boolean", "missing_criteria": "jsonb", "validation_issues": "jsonb", "error": "text",
    "prompt_version": "text", "codebook_version": "text", "xlsx_sha8": "text", "allowed_codes": "jsonb",
    "model": "text", "n_calls": "integer", "usage": "jsonb", "stop_reasons": "jsonb", "raw_responses": "jsonb",
    "request_id": "text", "outcome": "text", "review_sources": "jsonb", "grader_version": "text",
    "tool_choice": "text", "response_models": "jsonb", "extraction": "jsonb", "first_issues": "jsonb",
    "reveal_answer": "boolean", "feedback": "jsonb", "git_commit": "text", "cost_usd": "numeric",
    "code_candidates": "jsonb",   # 프롬프트 1.8~ 복수 코드 후보 (교수님 11/26)
    "justification_reason": "text",   # 프롬프트 1.9~ J 판정 근거 한 문장
    "other_code_candidates": "jsonb",   # 프롬프트 1.11~ 다른 R코드 오개념 (문항 코드 밖, 기록용)
}

_DDL = ["CREATE TABLE IF NOT EXISTS rv2_gradings ("
        "id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
        "created_at timestamptz NOT NULL DEFAULT now(), "
        + ", ".join(f"{c} {t}" for c, t in RV2_COLUMNS.items()) + ")"]
_DDL += [f"ALTER TABLE rv2_gradings ADD COLUMN IF NOT EXISTS {c} {t}" for c, t in RV2_COLUMNS.items()]
_DDL += ["CREATE INDEX IF NOT EXISTS rv2_gradings_problem_idx ON rv2_gradings (problem_id)",
         "CREATE INDEX IF NOT EXISTS rv2_gradings_student_idx ON rv2_gradings (student_id)",
         "CREATE INDEX IF NOT EXISTS rv2_gradings_created_idx ON rv2_gradings (created_at)"]

# lesson_events: 학생 화면(student.html)이 보내는 수업 이벤트 (/lesson_events).
# 자주 찾는 값만 컬럼으로 빼고, 프론트가 보낸 본문 전체는 payload(jsonb)에 그대로 둔다
# (hint_used, lines_edited의 ocr_original·submitted, grade_shown의 line_mapping 등).
EVENT_COLUMNS = {
    "student_id": "text", "problem_id": "text", "attempt": "integer", "event": "text",
    "answer_id": "text", "client_ts": "text", "client": "text", "mock": "text",
    "payload": "jsonb", "request_id": "text", "git_commit": "text",
    # 12/4: 일반 재시도와 미완·기권 재시도를 구분하는 상태값 (화면이 보냄)
    "result_status": "text",   # grade_shown·grade_done: pass | retry | incomplete | abstain | rewrite
    "retry_reason": "text",    # 2차 problem_start: 왜 다시 푸는지 (retry | incomplete | abstain)
    # 12/5: 태블릿이 붙이는 이벤트 고유 번호. 저장됐다는 답을 못 받으면 태블릿이 다시 보내므로 같은 번호는 한 번만 넣는다.
    "event_id": "text",
}

_DDL_EVENTS = ["CREATE TABLE IF NOT EXISTS lesson_events ("
               "id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
               "created_at timestamptz NOT NULL DEFAULT now(), "
               + ", ".join(f"{c} {t}" for c, t in EVENT_COLUMNS.items()) + ")"]
_DDL_EVENTS += [f"ALTER TABLE lesson_events ADD COLUMN IF NOT EXISTS {c} {t}" for c, t in EVENT_COLUMNS.items()]
_DDL_EVENTS += ["CREATE INDEX IF NOT EXISTS lesson_events_student_idx ON lesson_events (student_id)",
                "CREATE INDEX IF NOT EXISTS lesson_events_event_idx ON lesson_events (event)",
                "CREATE INDEX IF NOT EXISTS lesson_events_created_idx ON lesson_events (created_at)",
                "CREATE UNIQUE INDEX IF NOT EXISTS lesson_events_event_id_idx ON lesson_events (event_id) "
                "WHERE event_id IS NOT NULL"]

# ocr_images: /ocr에 들어온 손글씨 원본 이미지와 인식 결과 (교수님 요청: 원본 이미지 보관). 이미지는 bytea.
OCR_COLUMNS = {
    "ocr_id": "text", "student_id": "text", "problem_id": "text", "attempt": "integer",
    "mime_type": "text", "image": "bytea", "image_bytes": "integer", "image_sha256": "text",
    "gemini_steps": "jsonb", "mathpix_raw": "text", "cost_usd": "numeric", "error": "text",
    "request_id": "text", "git_commit": "text",
}

_DDL_OCR = ["CREATE TABLE IF NOT EXISTS ocr_images ("
            "id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
            "created_at timestamptz NOT NULL DEFAULT now(), "
            + ", ".join(f"{c} {t}" for c, t in OCR_COLUMNS.items()) + ")"]
_DDL_OCR += [f"ALTER TABLE ocr_images ADD COLUMN IF NOT EXISTS {c} {t}" for c, t in OCR_COLUMNS.items()]
_DDL_OCR += ["CREATE UNIQUE INDEX IF NOT EXISTS ocr_images_ocr_id_idx ON ocr_images (ocr_id)",
             "CREATE INDEX IF NOT EXISTS ocr_images_student_idx ON ocr_images (student_id, problem_id, attempt)"]

# student_ids: 연구 ID 자동 배정(12/7). 시작할 때 서버가 다음 번호를 매긴다(S001, S002 …). seq는 DB가 하나씩 올리므로
# 태블릿 여러 대가 동시에 시작해도 겹치지 않는다. temp_id는 태블릿이 만든 임시 번호(T-…)로, 같은 요청을 다시 보내도
# 같은 번호를 돌려주고, 인터넷이 끊겨 임시 번호로 진행한 학생을 나중에 서버 번호와 잇는 데 쓴다.
_DDL_IDS = ["CREATE TABLE IF NOT EXISTS student_ids ("
            "seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
            "created_at timestamptz NOT NULL DEFAULT now(), "
            "student_id text UNIQUE, temp_id text UNIQUE, offline boolean NOT NULL DEFAULT false, "
            "client text, request_id text, git_commit text)"]

_ready = False
_events_ready = False
_ocr_ready = False
_ids_ready = False
_lock = threading.Lock()


def enabled() -> bool:
    return bool(DATABASE_URL)


def _connect() -> Any:
    import psycopg
    return psycopg.connect(DATABASE_URL, connect_timeout=10)


def ensure_table() -> None:
    """테이블·컬럼·인덱스를 맞춘다 (프로세스당 한 번)."""
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        with _connect() as conn:
            for stmt in _DDL:
                conn.execute(stmt)
        _ready = True
        log.info("[DB] rv2_gradings 테이블 확인 완료")


def _value(col: str, v: Any) -> Any:
    if v is None:
        return None
    if RV2_COLUMNS[col] == "jsonb":
        from psycopg.types.json import Jsonb
        return Jsonb(v)
    if RV2_COLUMNS[col] == "text" and not isinstance(v, str):
        return str(v)
    return v


def insert_rv2(row: dict) -> None:
    """rv2_gradings에 1행. 모르는 키는 버린다. 실패하면 예외를 그대로 올린다."""
    ensure_table()
    cols = [c for c in RV2_COLUMNS if c in row]
    sql = (f"INSERT INTO rv2_gradings ({', '.join(cols)}) "
           f"VALUES ({', '.join(['%s'] * len(cols))})")
    with _connect() as conn:
        conn.execute(sql, [_value(c, row[c]) for c in cols])


def insert_rv2_if_absent(row: dict) -> bool:
    """태블릿이 다시 보낸 채점 결과(grade_record): 같은 answer_id가 이미 있으면 넣지 않는다.
    넣었으면 True, 이미 있었으면 False. 실패하면 예외."""
    ensure_table()
    cols = [c for c in RV2_COLUMNS if c in row]
    sql = (f"INSERT INTO rv2_gradings ({', '.join(cols)}) "
           f"SELECT {', '.join(['%s'] * len(cols))} "
           f"WHERE NOT EXISTS (SELECT 1 FROM rv2_gradings WHERE answer_id = %s)")
    with _connect() as conn:
        cur = conn.execute(sql, [_value(c, row[c]) for c in cols] + [row.get("answer_id")])
        inserted = (cur.rowcount or 0) > 0
        if not inserted and row.get("raw_responses") is not None:
            # 태블릿 재전송본(응답 원문 없음)이 먼저 들어갔으면 서버 보류 행의 응답 원문으로 채운다
            conn.execute("UPDATE rv2_gradings SET raw_responses = %s WHERE answer_id = %s AND raw_responses IS NULL",
                         [_value("raw_responses", row["raw_responses"]), row.get("answer_id")])
        return inserted


def ensure_events_table() -> None:
    """lesson_events 테이블·컬럼·인덱스를 맞춘다 (프로세스당 한 번)."""
    global _events_ready
    if _events_ready:
        return
    with _lock:
        if _events_ready:
            return
        with _connect() as conn:
            for stmt in _DDL_EVENTS:
                conn.execute(stmt)
        _events_ready = True
        log.info("[DB] lesson_events 테이블 확인 완료")


def insert_event(row: dict) -> None:
    """lesson_events에 1행. 모르는 키는 버린다. 실패하면 예외를 그대로 올린다."""
    from psycopg.types.json import Jsonb
    ensure_events_table()
    cols = [c for c in EVENT_COLUMNS if c in row]
    vals = [Jsonb(row[c]) if EVENT_COLUMNS[c] == "jsonb" and row[c] is not None else row[c] for c in cols]
    sql = (f"INSERT INTO lesson_events ({', '.join(cols)}) "
           f"VALUES ({', '.join(['%s'] * len(cols))})")
    if row.get("event_id"):   # 다시 보낸 이벤트는 한 번만 (이미 있으면 저장된 것으로 본다)
        sql += " ON CONFLICT (event_id) WHERE event_id IS NOT NULL DO NOTHING"
    with _connect() as conn:
        conn.execute(sql, vals)


def ensure_ocr_table() -> None:
    """ocr_images 테이블·컬럼·인덱스를 맞춘다 (프로세스당 한 번)."""
    global _ocr_ready
    if _ocr_ready:
        return
    with _lock:
        if _ocr_ready:
            return
        with _connect() as conn:
            for stmt in _DDL_OCR:
                conn.execute(stmt)
        _ocr_ready = True
        log.info("[DB] ocr_images 테이블 확인 완료")


def insert_ocr(row: dict) -> None:
    """ocr_images에 1행. 모르는 키는 버린다. 실패하면 예외를 그대로 올린다."""
    from psycopg.types.json import Jsonb
    ensure_ocr_table()
    cols = [c for c in OCR_COLUMNS if c in row]
    vals = [Jsonb(row[c]) if OCR_COLUMNS[c] == "jsonb" and row[c] is not None else row[c] for c in cols]
    sql = (f"INSERT INTO ocr_images ({', '.join(cols)}) "
           f"VALUES ({', '.join(['%s'] * len(cols))}) ON CONFLICT (ocr_id) DO NOTHING")   # 다시 보낸 이미지는 한 번만
    with _connect() as conn:
        conn.execute(sql, vals)


def ensure_ids_table() -> None:
    global _ids_ready
    if _ids_ready:
        return
    with _lock:
        if _ids_ready:
            return
        with _connect() as conn:
            for stmt in _DDL_IDS:
                conn.execute(stmt)
        _ids_ready = True
        log.info("[DB] student_ids 테이블 확인 완료")


def format_student_id(seq: int) -> str:
    return f"S{seq:03d}"


def assign_student_id(temp_id: str, offline: bool, client: Any, request_id: Any, git_commit: Any) -> str:
    """다음 연구 ID를 매겨 돌려준다. 같은 temp_id로 다시 오면 처음 매긴 번호를 그대로 돌려준다."""
    ensure_ids_table()
    with _connect() as conn:
        row = conn.execute("SELECT student_id FROM student_ids WHERE temp_id = %s", (temp_id,)).fetchone()
        if row and row[0]:
            return row[0]
        got = conn.execute(
            "INSERT INTO student_ids (temp_id, offline, client, request_id, git_commit) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (temp_id) DO NOTHING RETURNING seq",
            (temp_id, offline, client, request_id, git_commit)).fetchone()
        if not got:   # 같은 temp_id가 동시에 들어와 다른 요청이 먼저 넣었다
            row = conn.execute("SELECT seq, student_id FROM student_ids WHERE temp_id = %s", (temp_id,)).fetchone()
            if row[1]:
                return row[1]
            got = (row[0],)
        sid = format_student_id(got[0])
        conn.execute("UPDATE student_ids SET student_id = %s WHERE seq = %s", (sid, got[0]))
        return sid


def usage_by_day(days: int = 14) -> list:
    """/admin/usage용: 날짜(서울)·모델별 채점 수, 호출 수, 토큰, 비용."""
    ensure_table()
    sql = """
        SELECT to_char(created_at AT TIME ZONE 'Asia/Seoul', 'YYYY-MM-DD') AS day, model,
               count(*), coalesce(sum(n_calls), 0),
               coalesce(sum((usage->>'input_tokens')::bigint), 0),
               coalesce(sum((usage->>'output_tokens')::bigint), 0),
               coalesce(sum(cost_usd), 0), count(*) FILTER (WHERE cost_usd IS NULL)
        FROM rv2_gradings
        WHERE created_at >= now() - make_interval(days => %s)
        GROUP BY 1, 2 ORDER BY 1 DESC, 2"""
    with _connect() as conn:
        rows = conn.execute(sql, [days]).fetchall()
    return [{"day": d, "model": m, "gradings": n, "calls": int(c), "input_tokens": int(i), "output_tokens": int(o),
             "cost_usd": round(float(cost), 6), "unpriced": int(up)} for d, m, n, c, i, o, cost, up in rows]


def check() -> dict:
    """/health?deep=1용."""
    try:
        ensure_table()
        with _connect() as conn:
            n = conn.execute("SELECT count(*) FROM rv2_gradings").fetchone()[0]
        return {"ok": True, "backend": "postgres", "rows": n}
    except Exception as e:
        return {"ok": False, "backend": "postgres", "error": f"{type(e).__name__}: {str(e)[:200]}"}
