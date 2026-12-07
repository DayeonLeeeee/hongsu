# coding: utf-8
"""학생 화면이 보내는 수업 이벤트(/lesson_events)와 연구 ID 배정(/student_id).

본문: {"student_id", "problem_id", "attempt", "event", "answer_id", "ts", "client", 그 밖의 키}
이벤트 이름은 형식만 검사한다. 화면에 새 이벤트가 생겨도 기록이 버려지지 않게 하려고 목록으로 막지 않는다.
본문 전체를 payload에 그대로 저장한다.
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
        raise BadInput(f"event: 영문 소문자, 숫자, _로 40자 이내여야 함 ({event!r})")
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
    """grade_record는 DB에 못 넣었던 채점 결과를 태블릿이 다시 보낸 것이라 rv2_gradings에도 넣는다.
    둘 다 들어가야 True를 돌려준다. False면 태블릿이 다시 보낸다."""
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
    """이벤트 하나, 또는 {"events": [...]}로 여러 건. 태블릿은 saved가 true인 것만 보관함에서 지운다."""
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
                # 다시 보내도 소용없으니 이유를 같이 돌려준다
                results.append({"event_id": ev.get("event_id") if isinstance(ev, dict) else None,
                                "saved": False, "rejected": str(e)[:200]})
                continue
            results.append({"event_id": ev.get("event_id"), "saved": ok})
        return jsonify({"success": True, "results": results, "request_id": current_request_id()})
    if request.content_length and request.content_length > MAX_EVENT_BYTES:
        raise BadInput(f"이벤트 본문이 너무 큼 ({request.content_length}B, 최대 {MAX_EVENT_BYTES}B)")
    saved = _save(data)
    return jsonify({"success": True, "saved": saved, "request_id": current_request_id()})


# '시작하기'를 누르면 태블릿이 만든 임시 번호(T-...)를 보내고 서버가 S001, S002 순으로 매겨 준다.
# 같은 temp_id면 같은 번호를 준다. offline=true는 인터넷 없이 임시 번호로 수업한 뒤 나중에 붙이는 요청이다.
_TEMP_ID = re.compile(r"^T-[A-Za-z0-9]{6,32}$")


@bp.route("/student_id", methods=["POST"])
@rate_limited
def student_id() -> ResponseReturnValue:
    data = json_body()
    temp_id = get_str(data, "temp_id", max_len=40)
    if not _TEMP_ID.match(temp_id):
        raise BadInput("temp_id: T- 뒤에 영문, 숫자 6~32자")
    sid = storage.assign_student_id(temp_id, data.get("offline") is True,
                                    get_str(data, "client", max_len=100) or None,
                                    current_request_id(), rv2_grader.code_commit())
    if not sid:
        return jsonify({"error": "연구 ID를 매기지 못함", "temp_id": temp_id}), 503
    return jsonify({"student_id": sid, "temp_id": temp_id})
