# coding: utf-8
"""수업 이벤트 기록(/lesson_events): 학생 화면(student.html)이 보내는 문항 시작·채점 결과 봄·힌트 누름·문항 끝 등.

프론트(최준원, 2026-12-01 결정 문서)가 보내는 본문:
  {"student_id", "problem_id", "attempt", "event", "answer_id", "ts", "client", (mock), (그 밖의 키: extra)}
  event 예: lesson_start, problem_start, lines_edited, grade_shown, grade_done, grade_failed,
            hint_used, problem_done, solution_viewed, lesson_done, reset
이벤트 이름은 목록으로 막지 않는다(프론트가 새 이벤트를 더해도 기록이 버려지지 않도록). 형식만 검사한다.
본문 전체는 payload에 그대로 저장한다. 같은 기록이 태블릿 localStorage에도 있다.
"""
import re

from flask import Blueprint, jsonify, request
from flask.typing import ResponseReturnValue

import rv2_grader
from hongsu import storage
from hongsu.config import MAX_EVENT_BATCH, MAX_EVENT_BATCH_BYTES, MAX_EVENT_BYTES
from hongsu.guard import BadInput, get_int, get_str, json_body, rate_limited
from hongsu.logging_setup import current_request_id

bp = Blueprint("events", __name__)

_EVENT_NAME = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


def _row(data: dict) -> dict:
    if not isinstance(data, dict):
        raise BadInput("이벤트는 JSON 객체여야 함")
    event = get_str(data, "event", max_len=40)
    if not _EVENT_NAME.match(event):
        raise BadInput(f"event: 영문 소문자·숫자·_ 40자 이내여야 함 ({event!r})")
    attempt = data.get("attempt")
    return {
        "student_id": get_str(data, "student_id", max_len=100) or None,
        "problem_id": get_str(data, "problem_id", max_len=50) or None,
        "attempt": None if attempt is None else get_int(data, "attempt", 0, 0, 1000),
        "event": event,
        "answer_id": get_str(data, "answer_id", max_len=100) or None,
        "client_ts": get_str(data, "ts", max_len=40) or None,
        "client": get_str(data, "client", max_len=100) or None,
        "mock": get_str(data, "mock", max_len=40) or None,
        "result_status": get_str(data, "result_status", max_len=20) or None,
        "retry_reason": get_str(data, "retry_reason", max_len=20) or None,
        "event_id": get_str(data, "event_id", max_len=64) or None,
        "payload": data,
        "request_id": current_request_id(),
        "git_commit": rv2_grader.code_commit(),
    }


def _save(data: dict) -> bool:
    """이벤트 1건 저장. grade_record(서버가 DB에 못 넣었던 채점 결과를 태블릿이 다시 보낸 것)는
    rv2_gradings에도 넣는다. 둘 다 들어가야 True (아니면 태블릿이 다시 보낸다)."""
    row = _row(data)
    saved = storage.save_event(row)
    if row["event"] == "grade_record" and isinstance(data.get("grade"), dict):
        grade = dict(data["grade"])
        grade.setdefault("answer_id", row["answer_id"])
        grade.setdefault("student_id", row["student_id"])
        saved = storage.save_rv2_record(grade) and saved
    return saved


@bp.route("/lesson_events", methods=["POST"])
@rate_limited
def lesson_event() -> ResponseReturnValue:
    """한 건: 이벤트 객체. 여러 건(태블릿 보관함 재전송): {"events": [이벤트, ...]} 최대 MAX_EVENT_BATCH건.
    응답 saved(한 건) 또는 results[{event_id, saved}](여러 건): true일 때만 태블릿이 보관함에서 지운다."""
    data = json_body()
    if isinstance(data.get("events"), list):
        if request.content_length and request.content_length > MAX_EVENT_BATCH_BYTES:
            raise BadInput(f"이벤트 묶음이 너무 큼 ({request.content_length}B, 최대 {MAX_EVENT_BATCH_BYTES}B)")
        evs = data["events"]
        if len(evs) > MAX_EVENT_BATCH:
            raise BadInput(f"events: 한 번에 {MAX_EVENT_BATCH}건까지")
        results = []
        for ev in evs:
            try:
                ok = _save(ev)
            except BadInput as e:
                # 형식이 틀린 이벤트는 다시 보내도 같으므로 저장된 것으로 치지 않되, 이유를 돌려준다
                results.append({"event_id": ev.get("event_id") if isinstance(ev, dict) else None,
                                "saved": False, "rejected": str(e)[:200]})
                continue
            results.append({"event_id": ev.get("event_id"), "saved": ok})
        return jsonify({"success": True, "results": results, "request_id": current_request_id()})
    if request.content_length and request.content_length > MAX_EVENT_BYTES:
        raise BadInput(f"이벤트 본문이 너무 큼 ({request.content_length}B, 최대 {MAX_EVENT_BYTES}B)")
    saved = _save(data)
    return jsonify({"success": True, "saved": saved, "request_id": current_request_id()})


# ─── 연구 ID 자동 배정 (12/7) ───
# 학생 화면의 '시작하기'가 부른다. 태블릿이 만든 임시 번호(T-…)를 보내면 서버가 다음 번호(S001 …)를 매겨 돌려준다.
# 같은 temp_id로 다시 오면 같은 번호. offline=true는 인터넷이 끊겨 임시 번호로 수업을 한 뒤 나중에 이어 붙이는 요청.
_TEMP_ID = re.compile(r"^T-[A-Za-z0-9]{6,32}$")


@bp.route("/student_id", methods=["POST"])
@rate_limited
def student_id() -> ResponseReturnValue:
    data = json_body()
    temp_id = get_str(data, "temp_id", max_len=40)
    if not _TEMP_ID.match(temp_id):
        raise BadInput("temp_id: T- 뒤에 영문·숫자 6~32자")
    sid = storage.assign_student_id(temp_id, data.get("offline") is True,
                                    get_str(data, "client", max_len=100) or None,
                                    current_request_id(), rv2_grader.code_commit())
    if not sid:
        return jsonify({"error": "연구 ID를 매기지 못함", "temp_id": temp_id}), 503
    return jsonify({"student_id": sid, "temp_id": temp_id})
