# coding: utf-8
"""풀이 OCR(/ocr)과 자연어 수정(/refine). 학생이 OCR 결과를 확인·수정하는 단계."""
import base64
import re
import hashlib
import json
import uuid

from flask import Blueprint, jsonify
from flask.typing import ResponseReturnValue

import usage_cost
import rv2_grader
from hongsu import clients, storage
from hongsu import ocr as ocr_service
from hongsu.config import MATHPIX_APP_ID, MATHPIX_APP_KEY, MAX_ANSWER_CHARS, MODEL_GEMINI, MODEL_HAIKU
from hongsu.guard import BadInput, get_int, get_str, json_body, rate_limited
from hongsu.logging_setup import current_request_id, log
from hongsu.utils import make_image_block, normalize_plain, now_iso, parse_tool_use
from prompts import refine as p_refine

bp = Blueprint("ocr", __name__)

# 자연어 수정 도구 (tool_use 강제)
TOOL_REFINE_TEXT = {
    "name": "refine_ocr_text",
    "description": "사용자의 자연어 수정 지시를 반영해 OCR 평문을 갱신합니다.",
    "input_schema": {
        "type": "object",
        "properties": {
            "corrected_text": {"type": "string", "description": "수정된 최종 평문"},
            "changes": {
                "type": "array",
                "items": {"type": "string"},
                "description": "구체적 변경 내역 (예: 'log5 → log_5')",
            },
            "image_agreement": {
                "type": "string",
                "enum": ["matches", "disagrees", "unclear"],
                "description": "학생 수정이 원본 이미지와 일치하는지",
            },
            "note": {"type": "string", "description": "이미지와 불일치 시 안내, 없으면 빈 문자열"},
        },
        "required": ["corrected_text", "changes", "image_agreement", "note"],
    },
}


@bp.route("/ocr", methods=["POST"])
@rate_limited
def ocr_endpoint() -> ResponseReturnValue:
    """
    학생 풀이 OCR: Mathpix + Gemini Flash 병렬 실행 → 단계별 평문 텍스트 반환.
    줄별 텍스트(steps)는 Gemini 결과다. Mathpix 결과는 mathpix_raw로 함께 돌려준다.
    문제는 관리자가 텍스트로 등록하므로 OCR 대상 아님.
    입력: image(base64), mime_type, 선택 student_id·problem_id·attempt (원본 이미지 기록용)
    원본 이미지와 인식 결과는 ocr_images 테이블에 저장한다(교수님 요청). 응답의 ocr_id로 찾는다.
    """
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

        # 병렬 실행
        f_mathpix = ocr_service.submit_with_context(ocr_service.call_mathpix, image_b64, mime_type)
        f_gemini  = ocr_service.submit_with_context(ocr_service.call_gemini_ocr, image_b64, mime_type)
        mathpix_result = f_mathpix.result()
        gemini_result  = f_gemini.result()
        # 비용: Gemini는 토큰 단위, Mathpix는 요청 1건 단위 (usage_cost.py)
        g_usage = gemini_result.pop("_usage", None)
        g_cost = usage_cost.call_cost(MODEL_GEMINI, g_usage) if g_usage else None
        usage_cost.add("ocr", MODEL_GEMINI, g_usage, g_cost)
        m_cost = None
        if MATHPIX_APP_ID and MATHPIX_APP_KEY:      # 키가 없으면 Mathpix를 부르지 않는다
            m_cost = usage_cost.PER_REQUEST["mathpix"]
            usage_cost.add("ocr", "mathpix", None, m_cost)
        ocr_cost = round((g_cost or 0) + (m_cost or 0), 6) if g_cost is not None else None
        log.info(f"[OCR 비용] gemini={g_usage} ${g_cost if g_cost is not None else '?'} "
                 f"mathpix=${m_cost or 0}")

        log.info(f"→ Mathpix: {mathpix_result[:60]}")
        log.info(f"→ Gemini: {json.dumps(gemini_result, ensure_ascii=False)[:100]}")

        steps = gemini_result.get("steps", [])
        steps = [
            {"index": s.get("index", i + 1), "text": normalize_plain(s.get("text", ""))}
            for i, s in enumerate(steps)
        ]
        rec.update(gemini_steps=steps, mathpix_raw=mathpix_result, cost_usd=ocr_cost)
        saved = storage.save_ocr(rec)
        return jsonify({
            "success": True,
            "steps": steps,
            "mathpix_raw": mathpix_result,
            "cost_usd": ocr_cost,
            "ocr_id": rec["ocr_id"],
            "image_saved": saved,
            "timestamp": now_iso(),
        })

    except Exception as e:
        log.exception("[OCR 에러]")
        rec["error"] = f"{type(e).__name__}: {e}"[:500]
        saved = storage.save_ocr(rec)   # 인식이 실패해도 원본 이미지는 남긴다
        return jsonify({"success": False, "error": str(e), "ocr_id": rec["ocr_id"], "image_saved": saved}), 500


@bp.route("/ocr_image", methods=["POST"])
@rate_limited
def ocr_image_endpoint() -> ResponseReturnValue:
    """손글씨 원본 이미지만 저장한다(인식은 하지 않음). /ocr 응답이 image_saved=false였거나 /ocr 요청 자체가
    서버에 닿지 않았을 때, 태블릿이 보관해 둔 이미지를 저장될 때까지 다시 보낸다.
    입력: ocr_id(태블릿이 받은 값 또는 태블릿이 만든 값), image(base64), mime_type, student_id·problem_id·attempt,
    선택 steps(태블릿이 받은 인식 결과), note(왜 다시 보내는지). 같은 ocr_id는 한 번만 저장된다."""
    data = json_body()
    ocr_id = get_str(data, "ocr_id", max_len=64)
    if not re.match(r"^[A-Za-z0-9_-]{8,64}$", ocr_id or ""):
        raise BadInput("ocr_id: 영문·숫자·-·_ 8~64자")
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


@bp.route("/refine", methods=["POST"])
@rate_limited
def refine_endpoint() -> ResponseReturnValue:
    """
    사용자 자연어 지시로 OCR 평문 수정.
    풀이 단계 지정 수정도 여기서 처리 ("2단계에서 3+4로").
    """
    try:
        data = json_body()
        image_b64 = get_str(data, "image")
        mime_type = get_str(data, "mime_type", "image/jpeg", max_len=50)
        current_text = get_str(data, "current_text", max_len=MAX_ANSWER_CHARS)
        user_instruction = get_str(data, "instruction", max_len=1000)
        if not image_b64:
            raise BadInput("image: base64 이미지가 필요함")

        log.info(f"[수정 요청] instruction={user_instruction[:60]}")

        prompt = p_refine.build(current_text=current_text, user_instruction=user_instruction)

        response = clients.get_claude().messages.create(
            model=MODEL_HAIKU,
            max_tokens=1024,
            tools=[TOOL_REFINE_TEXT],
            tool_choice={"type": "tool", "name": "refine_ocr_text"},
            system="정확한 텍스트 편집자. 자연어 지시를 정확히 반영합니다.",
            messages=[{
                "role": "user",
                "content": [
                    make_image_block(image_b64, mime_type),
                    {"type": "text", "text": prompt},
                ]
            }],
        )
        u = getattr(response, "usage", None)
        usage = {k: (getattr(u, k, 0) or 0) for k in ("input_tokens", "output_tokens",
                                                     "cache_creation_input_tokens", "cache_read_input_tokens")}
        model = getattr(response, "model", None) or MODEL_HAIKU
        cost = usage_cost.call_cost(model, usage)
        usage_cost.add("refine", model, usage, cost)
        result = parse_tool_use(response)
        result["corrected_text"] = normalize_plain(result.get("corrected_text", ""))
        result["success"] = True
        result["timestamp"] = now_iso()

        result["usage"], result["cost_usd"] = usage, cost
        log.info(f"[수정 완료] changes={result.get('changes')}, agreement={result.get('image_agreement')} "
                 f"tokens={usage['input_tokens']}/{usage['output_tokens']} cost=${cost if cost is not None else '?'}")
        return jsonify(result)

    except BadInput:
        raise
    except Exception as e:
        log.exception("[수정 에러]")
        return jsonify({"success": False, "error": str(e)}), 500
