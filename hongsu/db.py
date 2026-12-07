# coding: utf-8
"""PostgreSQL 저장. DATABASE_URL이 있으면 Supabase 대신 여기에 저장한다.

테이블과 컬럼은 처음 쓸 때 IF NOT EXISTS로 맞추므로 SQL을 따로 실행하지 않아도 된다.
요청이 많지 않아서 저장할 때마다 새로 연결한다. DB가 재시작돼도 다음 저장은 된다.
"""
import threading
from typing import Any

from hongsu.config import DATABASE_URL
from hongsu.logging_setup import log

# sql/schema_hongsu_field.sql과 같아야 한다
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
    "code_candidates": "jsonb", "justification_reason": "text", "other_code_candidates": "jsonb",
}

_DDL = ["CREATE TABLE IF NOT EXISTS rv2_gradings ("
        "id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
        "created_at timestamptz NOT NULL DEFAULT now(), "
        + ", ".join(f"{c} {t}" for c, t in RV2_COLUMNS.items()) + ")"]
_DDL += [f"ALTER TABLE rv2_gradings ADD COLUMN IF NOT EXISTS {c} {t}" for c, t in RV2_COLUMNS.items()]
_DDL += ["CREATE INDEX IF NOT EXISTS rv2_gradings_problem_idx ON rv2_gradings (problem_id)",
         "CREATE INDEX IF NOT EXISTS rv2_gradings_student_idx ON rv2_gradings (student_id)",
         "CREATE INDEX IF NOT EXISTS rv2_gradings_created_idx ON rv2_gradings (created_at)"]

# lesson_events: 자주 찾는 값만 컬럼으로 빼고, 화면이 보낸 본문 전체는 payload에 둔다.
EVENT_COLUMNS = {
    "student_id": "text", "problem_id": "text", "attempt": "integer", "event": "text",
    "answer_id": "text", "client_ts": "text", "client": "text", "mock": "text",
    "payload": "jsonb", "request_id": "text", "git_commit": "text",
    "result_status": "text",   # grade_shown, grade_done: pass, retry, incomplete, abstain, rewrite
    "retry_reason": "text",    # 두 번째 problem_start: retry, incomplete, abstain
    "event_id": "text",        # 태블릿이 다시 보내도 한 번만 들어가게 하는 번호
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

# ocr_images: 손글씨 원본 이미지(bytea)와 인식 결과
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

# student_ids: 연구 ID(S001, S002 ...). seq를 DB가 올리므로 태블릿 여러 대가 동시에 시작해도 겹치지 않는다.
# temp_id는 태블릿이 만든 임시 번호다. 같은 요청이 다시 와도 같은 번호를 주고, 오프라인으로 진행한 학생을 나중에 잇는다.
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
    """모르는 키는 버린다."""
    ensure_table()
    cols = [c for c in RV2_COLUMNS if c in row]
    sql = (f"INSERT INTO rv2_gradings ({', '.join(cols)}) "
           f"VALUES ({', '.join(['%s'] * len(cols))})")
    with _connect() as conn:
        conn.execute(sql, [_value(c, row[c]) for c in cols])


def insert_rv2_if_absent(row: dict) -> bool:
    """같은 answer_id가 이미 있으면 넣지 않고 False."""
    ensure_table()
    cols = [c for c in RV2_COLUMNS if c in row]
    sql = (f"INSERT INTO rv2_gradings ({', '.join(cols)}) "
           f"SELECT {', '.join(['%s'] * len(cols))} "
           f"WHERE NOT EXISTS (SELECT 1 FROM rv2_gradings WHERE answer_id = %s)")
    with _connect() as conn:
        cur = conn.execute(sql, [_value(c, row[c]) for c in cols] + [row.get("answer_id")])
        inserted = (cur.rowcount or 0) > 0
        if not inserted and row.get("raw_responses") is not None:
            # 태블릿이 보낸 행(응답 원문 없음)이 먼저 들어갔으면 원문을 채운다
            conn.execute("UPDATE rv2_gradings SET raw_responses = %s WHERE answer_id = %s AND raw_responses IS NULL",
                         [_value("raw_responses", row["raw_responses"]), row.get("answer_id")])
        return inserted


def ensure_events_table() -> None:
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
    """모르는 키는 버린다."""
    from psycopg.types.json import Jsonb
    ensure_events_table()
    cols = [c for c in EVENT_COLUMNS if c in row]
    vals = [Jsonb(row[c]) if EVENT_COLUMNS[c] == "jsonb" and row[c] is not None else row[c] for c in cols]
    sql = (f"INSERT INTO lesson_events ({', '.join(cols)}) "
           f"VALUES ({', '.join(['%s'] * len(cols))})")
    if row.get("event_id"):   # 이미 있으면 저장된 것으로 본다
        sql += " ON CONFLICT (event_id) WHERE event_id IS NOT NULL DO NOTHING"
    with _connect() as conn:
        conn.execute(sql, vals)


def ensure_ocr_table() -> None:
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
    """모르는 키는 버린다."""
    from psycopg.types.json import Jsonb
    ensure_ocr_table()
    cols = [c for c in OCR_COLUMNS if c in row]
    vals = [Jsonb(row[c]) if OCR_COLUMNS[c] == "jsonb" and row[c] is not None else row[c] for c in cols]
    sql = (f"INSERT INTO ocr_images ({', '.join(cols)}) "
           f"VALUES ({', '.join(['%s'] * len(cols))}) ON CONFLICT (ocr_id) DO NOTHING")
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
    """같은 temp_id면 처음 매긴 번호를 돌려준다."""
    ensure_ids_table()
    with _connect() as conn:
        row = conn.execute("SELECT student_id FROM student_ids WHERE temp_id = %s", (temp_id,)).fetchone()
        if row and row[0]:
            return row[0]
        got = conn.execute(
            "INSERT INTO student_ids (temp_id, offline, client, request_id, git_commit) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (temp_id) DO NOTHING RETURNING seq",
            (temp_id, offline, client, request_id, git_commit)).fetchone()
        if not got:   # 같은 temp_id로 다른 요청이 먼저 넣었다
            row = conn.execute("SELECT seq, student_id FROM student_ids WHERE temp_id = %s", (temp_id,)).fetchone()
            if row[1]:
                return row[1]
            got = (row[0],)
        sid = format_student_id(got[0])
        conn.execute("UPDATE student_ids SET student_id = %s WHERE seq = %s", (sid, got[0]))
        return sid


def usage_by_day(days: int = 14) -> list:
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
    try:
        ensure_table()
        with _connect() as conn:
            n = conn.execute("SELECT count(*) FROM rv2_gradings").fetchone()[0]
        return {"ok": True, "backend": "postgres", "rows": n}
    except Exception as e:
        return {"ok": False, "backend": "postgres", "error": f"{type(e).__name__}: {str(e)[:200]}"}
