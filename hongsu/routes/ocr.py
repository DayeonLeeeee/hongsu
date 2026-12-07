# coding: utf-8
"""/ocr, /ocr_image"""
import base64
import re
import hashlib
import json
import uuid

from flask import Blueprint, jsonify
from flask.typing import ResponseReturnValue

import usage_cost
import rv2_grader
from hongsu import storage
from hongsu import ocr as ocr_service
from hongsu.config import MODEL_GEMINI
from hongsu.guard import BadInput, get_int, get_str, json_body, rate_limited
from hongsu.logging_setup import current_request_id, log
from hongsu.utils import normalize_plain, now_iso

bp = Blueprint("ocr", __name__)

@bp.route("/ocr", methods=["POST"])
@rate_limited
def ocr_endpoint() -> ResponseReturnValue:
    # steps는 Gemini. 이미지는 ocr_images에 저장
    data = json_body()
    image_b64 = get_str(data, "image")
    mime_type = get_str(data, "mime_type", "image/jpeg", max_len=50)
    if not image_b64:
        raise BadInput("image: base64 이미지가 필요함")
    try:
        image_bytes = base64.b64decode(image_b64)
    except (ValueError, TypeError):
        raise BadInput("image: base64가 아님")
    attempt = data.get("attempt")
    rec = {
        "ocr_id": uuid.uuid4().hex,
        "student_id": get_str(data, "student_id", max_len=100) or None,
        "problem_id": get_str(data, "problem_id", max_len=50) or None,
        "attempt": None if attempt is None else get_int(data, "attempt", 0, 0, 1000),
        "mime_type": mime_type, "image": image_bytes, "image_bytes": len(image_bytes),
        "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
        "request_id": current_request_id(), "git_commit": rv2_grader.code_commit(),
    }
    try:
        log.info(f"[OCR 요청] 이미지={len(image_b64)//1024}KB")

        gemini_result = ocr_service.call_gemini_ocr(image_b64, mime_type)
        g_usage = gemini_result.pop("_usage", None)
        g_cost = usage_cost.call_cost(MODEL_GEMINI, g_usage) if g_usage else None
        usage_cost.add("ocr", MODEL_GEMINI, g_usage, g_cost)
        ocr_cost = round(g_cost, 6) if g_cost is not None else None
        log.info(f"[OCR 비용] gemini={g_usage} ${g_cost if g_cost is not None else '?'}")

        log.info(f"→ Gemini: {json.dumps(gemini_result, ensure_ascii=False)[:100]}")

        steps = gemini_result.get("steps", [])
        steps = [
            {"index": s.get("index", i + 1), "text": normalize_plain(s.get("text", ""))}
            for i, s in enumerate(steps)
        ]
        rec.update(gemini_steps=steps, cost_usd=ocr_cost)
        saved = storage.save_ocr(rec)
        return jsonify({
            "success": True,
            "steps": steps,
            "cost_usd": ocr_cost,
            "ocr_id": rec["ocr_id"],
            "image_saved": saved,
            "timestamp": now_iso(),
        })

    except Exception as e:
        log.exception("[OCR 에러]")
        rec["error"] = f"{type(e).__name__}: {e}"[:500]
        saved = storage.save_ocr(rec)   # 실패해도 이미지는 남김
        return jsonify({"success": False, "error": str(e), "ocr_id": rec["ocr_id"], "image_saved": saved}), 500


@bp.route("/ocr_image", methods=["POST"])
@rate_limited
def ocr_image_endpoint() -> ResponseReturnValue:
    # /ocr에서 이미지 저장 못 했을 때 태블릿이 다시 보내는 곳
    data = json_body()
    ocr_id = get_str(data, "ocr_id", max_len=64)
    if not re.match(r"^[A-Za-z0-9_-]{8,64}$", ocr_id or ""):
        raise BadInput("ocr_id: 영문, 숫자, -, _로 8~64자")
    image_b64 = get_str(data, "image")
    if not image_b64:
        raise BadInput("image: base64 이미지가 필요함")
    try:
        image_bytes = base64.b64decode(image_b64)
    except (ValueError, TypeError):
        raise BadInput("image: base64가 아님")
    attempt = data.get("attempt")
    steps = data.get("steps") if isinstance(data.get("steps"), list) else None
    rec = {
        "ocr_id": ocr_id,
        "student_id": get_str(data, "student_id", max_len=100) or None,
        "problem_id": get_str(data, "problem_id", max_len=50) or None,
        "attempt": None if attempt is None else get_int(data, "attempt", 0, 0, 1000),
        "mime_type": get_str(data, "mime_type", "image/jpeg", max_len=50), "image": image_bytes,
        "image_bytes": len(image_bytes), "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
        "gemini_steps": steps,
        "error": ("태블릿 재전송: " + (get_str(data, "note", max_len=200) or ""))[:500],
        "request_id": current_request_id(), "git_commit": rv2_grader.code_commit(),
    }
    saved = storage.save_ocr(rec)
    return jsonify({"success": True, "saved": saved, "ocr_id": ocr_id, "request_id": current_request_id()})
