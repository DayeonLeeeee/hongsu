# coding: utf-8
"""풀이 OCR (Gemini)"""
import base64
import json

import usage_cost

from hongsu import clients
from hongsu.logging_setup import log
from prompts import ocr as p_ocr


def call_gemini_ocr(image_b64: str, mime_type: str) -> dict:
    instruction = p_ocr.build_solution_ocr_prompt()
    try:
        model = clients.get_gemini_model()
        response = model.generate_content(
            [instruction, {"mime_type": mime_type, "data": base64.b64decode(image_b64)}],
            generation_config={"response_mime_type": "application/json"},
        )
        usage = usage_cost.gemini_usage(response)   # 파싱 실패해도 토큰은 씀
        try:
            out = json.loads(response.text)
        except (json.JSONDecodeError, ValueError):
            log.warning("[Gemini OCR 실패] JSON 아님")
            out = {"steps": []}
        out = out if isinstance(out, dict) else {"steps": []}
        out["_usage"] = usage
        return out
    except Exception as e:
        log.warning(f"[Gemini OCR 실패] {e}")
        return {"steps": []}
