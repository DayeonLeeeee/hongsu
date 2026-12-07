# coding: utf-8
"""서버 엔드포인트 테스트 (외부 API 없음: Claude, Gemini, Supabase는 가짜로 바꾼다).

실행: 저장소 루트에서  python -m pytest tests -q
"""
import base64
import json
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("ANTHROPIC_API_KEY", "test")

from tests.test_rv2_sanitize import _tool_block, good  # noqa: E402

ANSWER = "1) f(1)=a\n2) f^(-1)(a)=2"

# URL 목록. 구조 바꿔도 그대로여야 함
EXPECTED_ROUTES = {
    "POST /ocr", "POST /refine", "POST /grade", "POST /measure_consistency",
    "GET /admin/problems", "POST /admin/problems", "GET /admin/problems/<pid>",
    "PUT /admin/problems/<pid>", "DELETE /admin/problems/<pid>", "POST /admin/problems/bulk",
    "POST /admin/rv2/reload", "POST /master_solution",
    "POST /results", "GET /results", "GET /results/<rid>", "GET /stats/error_distribution",
    "GET /results/export", "GET /health", "GET /admin/usage", "GET /student", "GET /manifest.json",
    "POST /lesson_events",
    "POST /ocr_image",
    "POST /student_id",
}


class FakeClaude:
    def __init__(self):
        self.calls = []
        self.result = None   # 채점 응답을 바꾸려면 테스트에서 dict를 넣는다
        self.messages = SimpleNamespace(create=self._create)
        self.models = SimpleNamespace(retrieve=lambda m: SimpleNamespace(id=m))

    def _create(self, **kw):
        self.calls.append(kw)
        if kw["tools"][0]["name"] == "refine_ocr_text":
            inp = {"corrected_text": "f(1) = \\frac{1}{2}", "changes": ["1/2"], "image_agreement": "matches", "note": ""}
        else:
            inp = self.result or good()
        return SimpleNamespace(content=[_tool_block(inp)], stop_reason="end_turn", model=kw["model"],
                               usage=SimpleNamespace(input_tokens=1, output_tokens=1,
                                                     cache_creation_input_tokens=0, cache_read_input_tokens=0))


class FakeGemini:
    def generate_content(self, parts, generation_config=None):
        return SimpleNamespace(text=json.dumps({"steps": [{"index": 1, "text": "f(x)=\\sqrt{x}"}]}),
                               usage_metadata=SimpleNamespace(prompt_token_count=1000, candidates_token_count=100,
                                                              thoughts_token_count=300))


@pytest.fixture()
def env(monkeypatch):
    import hongsu.clients as clients
    import hongsu_server
    fake = FakeClaude()
    monkeypatch.setattr(clients, "get_claude", lambda: fake)
    monkeypatch.setattr(clients, "get_supabase", lambda: None)
    monkeypatch.setattr(clients, "get_gemini_model", lambda: FakeGemini())
    from hongsu import guard
    guard.reset()   # 요청 횟수 카운터는 테스트마다 새로
    import usage_cost
    usage_cost.reset()
    from hongsu import storage
    storage._pending.clear()   # DB 보류 행도 테스트마다 비운다
    storage._event_pending.clear()
    storage._ocr_pending.clear()
    storage._mem_ids.clear()
    return SimpleNamespace(client=hongsu_server.app.test_client(), app=hongsu_server.app, claude=fake)


def test_routes_unchanged(env):
    got = {f"{m} {r.rule}" for r in env.app.url_map.iter_rules() if r.endpoint != "static"
           for m in r.methods if m not in ("HEAD", "OPTIONS")}
    assert got == EXPECTED_ROUTES


def test_grade_returns_outcome_and_request_id(env):
    r = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER},
                        headers={"X-Request-ID": "t-1"})
    j = r.get_json()
    assert r.status_code == 200 and j["success"]
    assert j["outcome"] == "graded" and j["main_error_code"] == "R8"
    assert j["completion_status"] == "complete" and j["is_correct"] is False
    assert j["request_id"] == "t-1" and r.headers["X-Request-ID"] == "t-1"
    assert j["model"] == j["response_models"][0]


def test_grade_blank_answer_skips_llm(env):
    j = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ""}).get_json()
    assert j["outcome"] == "not_attempted" and env.claude.calls == []


def test_grade_rejects_unknown_problem_and_bad_mode(env):
    assert env.client.post("/grade", json={"problem_id": "NOPE", "solution_text": ANSWER}).status_code == 400
    assert env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER,
                                           "mode": "bad"}).status_code == 400


def test_measure_consistency_keeps_outer_request_id(env):
    """내부에서 /grade 다시 부를 때 바깥 요청 죽던 버그"""
    r = env.client.post("/measure_consistency", json={"problem_id": "INV-R-01", "solution_text": ANSWER,
                                                      "n_runs": 2}, headers={"X-Request-ID": "outer"})
    j = r.get_json()
    assert r.status_code == 200 and j["code_consistency"] == 1.0
    assert r.headers["X-Request-ID"] == "outer"
    assert all(run["request_id"] != "outer" for run in j["runs"])


def test_ocr_and_refine_normalize_latex(env):
    img = base64.b64encode(b"img").decode()
    j = env.client.post("/ocr", json={"image": img}).get_json()
    assert j["steps"] == [{"index": 1, "text": "f(x)=√x"}]
    j = env.client.post("/refine", json={"image": img, "current_text": "f(1)", "instruction": "x"}).get_json()
    assert j["success"] and j["corrected_text"] == "f(1) = (1/2)"


def test_problem_crud_and_reload(env):
    c = env.client
    pid = c.post("/admin/problems", json={"title": "t"}).get_json()["id"]
    assert c.put(f"/admin/problems/{pid}", json={"title": "t2", "id": "x"}).get_json()["problem"]["id"] == pid
    assert c.delete(f"/admin/problems/{pid}").get_json()["success"]
    assert c.get(f"/admin/problems/{pid}").status_code == 404
    assert c.post("/admin/rv2/reload").get_json()["problems"] >= 1
    assert c.get("/admin/problems/INV-R-01").status_code == 200


def test_results_stats_and_export(env):
    c = env.client
    c.post("/results", json={"problem_id": "INV-R-01", "is_correct": False, "main_error_code": "R8"})
    assert c.get("/stats/error_distribution").get_json()["distribution"].get("R8", 0) >= 1
    r = c.get("/results/export")
    assert r.status_code == 200 and r.data.decode("utf-8").startswith("result_id,")


def test_health_and_pages(env):
    c = env.client
    assert c.get("/health").get_json()["status"] == "ok"
    j = c.get("/health?deep=1").get_json()
    assert j["checks"]["claude"]["ok"] is True and j["checks"]["supabase"]["ok"] is False
    for path in ("/student", "/manifest.json"):
        assert c.get(path).status_code == 200


def test_postgres_storage_when_database_url_set(env, monkeypatch):
    """DATABASE_URL이 있으면 Postgres에 저장한다. DB에 못 붙어도 채점 응답은 나가고 /health가 알려 준다."""
    import hongsu.db as db
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://u:p@127.0.0.1:1/x")
    monkeypatch.setattr(db, "_ready", False)
    saved = []
    monkeypatch.setattr(db, "insert_rv2", lambda row: saved.append(row))
    r = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER})
    assert r.get_json()["success"] and saved and saved[0]["problem_id"] == "INV-R-01"
    assert "raw_responses" in saved[0] and "outcome" in saved[0]
    assert "reveal_answer" in saved[0] and "feedback" in saved[0]
    monkeypatch.undo()
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://u:p@127.0.0.1:1/x")
    monkeypatch.setattr(db, "_ready", False)
    import hongsu.clients as clients
    monkeypatch.setattr(clients, "get_claude", lambda: env.claude)
    r = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER})
    assert r.get_json()["success"]          # 저장 실패해도 채점은 응답
    j = env.client.get("/health?deep=1").get_json()
    assert j["checks"]["db"]["ok"] is False and "supabase" not in j["checks"]


# 통합: /grade 전체 흐름


def _saved(monkeypatch):
    from hongsu import storage
    rows = []
    monkeypatch.setattr(storage, "save_rv2", lambda r: rows.append(r))
    return rows


def test_grade_from_ocr_steps_numbers_lines_and_saves(env, monkeypatch):
    """학생 화면 경로: OCR로 확인한 단계(solution_steps) → 줄 번호 붙은 답안으로 채점, 저장."""
    rows = _saved(monkeypatch)
    steps = [{"index": 1, "text": "f(1)=a"}, {"index": 2, "text": "f^(-1)(a)=2"}]
    j = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_steps": steps,
                                        "student_id": "s1", "attempt_count": 2}).get_json()
    assert j["success"] and j["outcome"] == "graded"
    assert "1) f(1)=a\n2) f^(-1)(a)=2" in env.claude.calls[0]["messages"][0]["content"]
    assert len(rows) == 1 and rows[0]["answer_text"] == "1) f(1)=a\n2) f^(-1)(a)=2"
    assert rows[0]["student_id"] == "s1" and rows[0]["raw_responses"] and rows[0]["reveal_answer"] is False


def test_grade_image_only_is_rejected_without_llm(env):
    r = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_image_b64": "QUJD"})
    assert r.status_code == 400 and env.claude.calls == []


def test_grade_abstain_goes_to_review_and_reveal_after_3_wrong(env, monkeypatch):
    rows = _saved(monkeypatch)
    res = good()
    res.update(main_error_code=None, review_needed=True, review_reason="기준표 밖 오류")
    env.claude.result = res
    j = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER,
                                        "attempt_count": 4}).get_json()
    assert j["outcome"] == "review" and j["review_sources"] == ["model"] and j["review_needed"]
    assert j["reveal_answer"] is True and rows[0]["outcome"] == "review"


def test_grade_incomplete_answer(env):
    res = good()
    # 요구 항목이 빠졌지만 끝까지 쓰고 답을 낸 오답(A-05-B 같은 경우): 오답 그대로
    res.update(response_complete=False, stopped_midway=False, missing_criteria=["5"])
    env.claude.result = res
    j = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER}).get_json()
    assert j["outcome"] == "incomplete" and j["missing_criteria"] == [5]
    assert j["completion_status"] == "complete" and j["is_correct"] is False


def test_grade_stopped_midway_is_not_graded_right_or_wrong(env):
    """중간에 멈춘 답안만 is_correct=None"""
    res = good()
    res.update(response_complete=False, stopped_midway=True, missing_criteria=["5"])
    env.claude.result = res
    j = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER}).get_json()
    assert j["stopped_midway"] is True and j["completion_status"] == "incomplete" and j["is_correct"] is None


def test_grade_api_failure_still_answers_with_error(env, monkeypatch):
    def boom(**kw):
        raise RuntimeError("overloaded")
    monkeypatch.setattr(env.claude.messages, "create", boom)
    j = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER}).get_json()
    assert j["success"] is False and j["outcome"] == "error" and "overloaded" in j["error"]


# 통합: /admin/problems


def test_problem_list_filter_and_bulk(env):
    c = env.client
    added = c.post("/admin/problems/bulk", json={"problems": [{"title": "a", "unit": "유리함수"},
                                                             {"id": "Z1", "title": "b", "unit": "유리함수"}]})
    ids = added.get_json()["added_ids"]
    assert ids[1] == "Z1" and len(ids) == 2
    j = c.get("/admin/problems?unit=유리함수").get_json()
    assert {p["id"] for p in j["problems"]} >= set(ids) and all(p["unit"] == "유리함수" for p in j["problems"])
    assert any(p["id"] == "INV-R-01" for p in c.get("/admin/problems").get_json()["problems"])
    for pid in ids:
        c.delete(f"/admin/problems/{pid}")


def test_problem_unknown_id_is_404(env):
    c = env.client
    assert c.get("/admin/problems/NOPE").status_code == 404
    assert c.put("/admin/problems/NOPE", json={"title": "x"}).status_code == 404
    assert c.delete("/admin/problems/NOPE").status_code == 404


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="실제 PostgreSQL이 있을 때만 (TEST_DATABASE_URL)")
def test_postgres_real_roundtrip(env, monkeypatch):
    """빈 DB에 테이블을 만들고, /grade 결과가 jsonb, 한글까지 그대로 들어가는지."""
    import psycopg
    import hongsu.db as db
    url = os.environ["TEST_DATABASE_URL"]
    with psycopg.connect(url) as conn:
        conn.execute("DROP TABLE IF EXISTS rv2_gradings, gradings")
    monkeypatch.setattr(db, "DATABASE_URL", url)
    monkeypatch.setattr(db, "_ready", False)
    text = ANSWER + "\n3) 답 5 (f⁻¹ 확인)"
    env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": text})
    assert db.check() == {"ok": True, "backend": "postgres", "rows": 1}
    with psycopg.connect(url) as conn:
        row = conn.execute("SELECT answer_text, lines, outcome, reveal_answer, raw_responses IS NOT NULL "
                           "FROM gradings").fetchone()
    assert row[0] == text and row[1][1]["code"] == "R8" and row[2] == "graded"
    assert row[3] is False and row[4] is True
    days = db.usage_by_day(7)
    assert days[0]["gradings"] == 1 and days[0]["cost_usd"] > 0 and days[0]["unpriced"] == 0
    assert env.client.get("/admin/usage").get_json()["db"]["total_gradings"] == 1


# 입력 검증, 요청 제한


@pytest.mark.parametrize("path,body", [
    ("/grade", None),
    ("/grade", {"problem_id": "INV-R-01", "solution_text": ANSWER, "attempt_count": "많이"}),
    ("/grade", {"problem_id": "INV-R-01", "solution_text": ANSWER, "attempt_count": 0}),
    ("/grade", {"problem_id": "INV-R-01", "solution_text": "가" * 5001}),
    ("/grade", {"problem_id": "INV-R-01", "solution_steps": "1) f(1)=3"}),
    ("/grade", {"problem_id": "INV-R-01", "solution_steps": [{"text": "x"}] * 61}),
    ("/grade", {"problem_id": "INV-R-01", "solution_text": ANSWER, "input_status": "blank"}),
    ("/grade", {"problem_id": ["INV-R-01"], "solution_text": ANSWER}),
    ("/ocr", {"mime_type": "image/png"}),
    ("/refine", {"image": "QUJD", "instruction": "x" * 1001}),
    ("/measure_consistency", {"problem_id": "INV-R-01", "solution_text": ANSWER, "n_runs": "x"}),
    ("/admin/problems", None),
    ("/admin/problems/bulk", {"problems": "A"}),
    ("/results", None),
    ("/master_solution", None),
])
def test_bad_input_is_400_not_500_and_costs_nothing(env, path, body):
    r = env.client.post(path, json=body) if body is not None else env.client.post(path, data="x")
    assert r.status_code == 400, (path, r.status_code, r.get_json())
    assert r.get_json()["success"] is False and r.get_json()["error"]
    assert env.claude.calls == []


def test_numbers_as_strings_still_work(env):
    j = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER,
                                        "attempt_count": "2", "student_id": 1234}).get_json()
    assert j["success"] and j["attempt_count"] == 2 and j["student_id"] == "1234"


def test_too_large_body_is_413(env, monkeypatch):
    env.app.config["MAX_CONTENT_LENGTH"], old = 1000, env.app.config["MAX_CONTENT_LENGTH"]
    try:
        assert env.client.post("/ocr", json={"image": "A" * 2000}).status_code == 413
    finally:
        env.app.config["MAX_CONTENT_LENGTH"] = old


def test_rate_limit_per_student_and_ip(env, monkeypatch):
    from hongsu import guard
    monkeypatch.setattr(guard, "RATE_LIMIT_PER_MIN", 2)
    monkeypatch.setattr(guard, "RATE_LIMIT_IP_PER_MIN", 3)
    body = {"problem_id": "INV-R-01", "solution_text": ANSWER, "student_id": "s1"}
    assert [env.client.post("/grade", json=body).status_code for _ in range(3)] == [200, 200, 429]
    r = env.client.post("/grade", json=body)
    assert int(r.headers["Retry-After"]) > 0 and "학생별" in r.get_json()["error"]
    other = dict(body, student_id="s2")    # 다른 학생: 학생 한도는 따로, 같은 교실 IP 한도는 공유
    assert env.client.post("/grade", json=other).status_code == 200
    assert env.client.post("/grade", json=other).status_code == 429   # IP 3회 초과
    assert "IP별" in env.client.post("/grade", json=other).get_json()["error"]
    # 다른 IP(X-Forwarded-For)의 학생은 영향 없음, 다른 엔드포인트도 따로 센다
    assert env.client.post("/grade", json=dict(body, student_id="s3"),
                           headers={"X-Forwarded-For": "10.0.0.9"}).status_code == 200
    assert env.client.post("/refine", json={"image": "QUJD", "current_text": "a", "instruction": "b",
                                            "student_id": "s1"}).status_code == 200
    assert len([c for c in env.claude.calls if c["tools"][0]["name"] != "refine_ocr_text"]) == 4


def test_rate_limit_skips_internal_consistency_calls(env, monkeypatch):
    from hongsu import guard
    monkeypatch.setattr(guard, "RATE_LIMIT_PER_MIN", 1)
    monkeypatch.setattr(guard, "RATE_LIMIT_IP_PER_MIN", 1)
    r = env.client.post("/measure_consistency", json={"problem_id": "INV-R-01", "solution_text": ANSWER,
                                                      "n_runs": 3, "student_id": "s1"})
    assert r.status_code == 200 and len(r.get_json()["runs"]) == 3 and all(x["success"] for x in r.get_json()["runs"])


def test_rate_limit_off_with_zero(env, monkeypatch):
    from hongsu import guard
    monkeypatch.setattr(guard, "RATE_LIMIT_PER_MIN", 0)
    monkeypatch.setattr(guard, "RATE_LIMIT_IP_PER_MIN", 0)
    body = {"problem_id": "INV-R-01", "solution_text": ""}
    assert all(env.client.post("/grade", json=body).status_code == 200 for _ in range(5))


def test_git_commit_recorded_in_result_health_and_saved_row(env, monkeypatch):
    import rv2_grader
    monkeypatch.setattr(rv2_grader, "_COMMIT", "abc123def456")
    monkeypatch.setattr(rv2_grader, "_COMMIT_DONE", True)
    rows = _saved(monkeypatch)
    j = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER}).get_json()
    assert j["git_commit"] == "abc123def456" and rows[0]["git_commit"] == "abc123def456"
    blank = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ""}).get_json()
    assert blank["git_commit"] == "abc123def456"
    assert env.client.get("/health").get_json()["git_commit"] == "abc123def456"


def test_code_commit_prefers_deploy_env(monkeypatch):
    import rv2_grader
    monkeypatch.setattr(rv2_grader, "_COMMIT", None)       # 테스트 뒤 원래 값으로 돌아가게
    monkeypatch.setattr(rv2_grader, "_COMMIT_DONE", False)
    monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA", "0123456789abcdef0123")
    assert rv2_grader.code_commit() == "0123456789ab"


def test_usage_endpoint_counts_grade_and_refine(env):
    c = env.client
    j = c.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER}).get_json()
    assert j["cost_usd"] == pytest.approx((1 * 4 + 1 * 20) / 1_000_000)     # FakeClaude: 1/1 토큰, Opus 5.5
    c.post("/refine", json={"image": "QUJD", "current_text": "a", "instruction": "b"})
    c.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ""})   # 백지: 호출 없음 → 세지 않음
    u = c.get("/admin/usage").get_json()
    kinds = {(r["kind"], r["requests"]) for r in u["process"]}
    assert ("grade", 1) in kinds and ("refine", 1) in kinds and u["db"] is None
    assert u["prices_checked"] and c.get("/admin/usage?days=0").status_code == 400


def test_ocr_cost_counts_gemini_tokens(env):
    import usage_cost
    img = base64.b64encode(b"img").decode()
    j = env.client.post("/ocr", json={"image": img}).get_json()
    gemini = (1000 * 0.30 + (100 + 300) * 2.50) / 1_000_000          # thinking 토큰도 출력 요금
    assert "_usage" not in j and "mathpix_raw" not in j and j["cost_usd"] == pytest.approx(gemini)
    rows = {r["model"]: r for r in usage_cost.snapshot() if r["kind"] == "ocr"}
    assert set(rows) == {"gemini-2.5-flash"} and rows["gemini-2.5-flash"]["output_tokens"] == 400


# 점검 때 고친 것들


def test_answer_ids_unique_within_same_second(env, monkeypatch):
    """같은 문항을 같은 초에 낸 학생끼리 answer_id가 겹치지 않아야 한다 (교실 동시 제출)."""
    from hongsu.routes import grade as grade_route
    monkeypatch.setattr(grade_route, "now_iso", lambda: "2026-11-25T10:00:00.000001")
    ids = {env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ""}).get_json()["answer_id"]
           for _ in range(20)}
    assert len(ids) == 20 and all(i.startswith("A-20261125T100000-INV-R-01-") for i in ids)


def test_rate_limit_uses_x_real_ip_over_forwarded_for(env, monkeypatch):
    """Railway 엣지가 덮어쓰는 X-Real-IP 기준. X-Forwarded-For를 바꿔 보내도 같은 IP로 센다."""
    from hongsu import guard
    monkeypatch.setattr(guard, "RATE_LIMIT_IP_PER_MIN", 2)
    body = {"problem_id": "INV-R-01", "solution_text": ""}
    codes = [env.client.post("/grade", json=body, headers={"X-Real-IP": "1.2.3.4", "X-Forwarded-For": f"9.9.9.{i}"}
                             ).status_code for i in range(3)]
    assert codes == [200, 200, 429]
    assert env.client.post("/grade", json=body, headers={"X-Real-IP": "5.6.7.8"}).status_code == 200


def test_admin_token_guards_admin_writes_when_set(env, monkeypatch):
    from hongsu import config
    c = env.client
    assert c.post("/admin/problems", json={"title": "t"}).status_code == 200       # 토큰 미설정: 예전처럼 열림
    monkeypatch.setattr(config, "ADMIN_TOKEN", "s3cret")
    assert c.post("/admin/problems", json={"title": "t"}).status_code == 401
    assert c.delete("/admin/problems/INV-R-01").status_code == 401
    assert c.post("/admin/rv2/reload").status_code == 401 and c.get("/admin/usage").status_code == 401
    assert c.post("/admin/problems/bulk", json={"problems": []}, headers={"X-Admin-Token": "wrong"}).status_code == 401
    ok = c.post("/admin/problems", json={"title": "t"}, headers={"X-Admin-Token": "s3cret"})
    assert ok.status_code == 200
    c.delete(f"/admin/problems/{ok.get_json()['id']}", headers={"X-Admin-Token": "s3cret"})
    # 학생 화면이 쓰는 읽기는 그대로 열려 있다
    assert c.get("/admin/problems").status_code == 200 and c.get("/admin/problems/INV-R-01").status_code == 200


def test_failed_db_saves_are_kept_and_retried_in_order(env, monkeypatch):
    """DB가 잠깐 죽어도 채점 기록을 잃지 않는다: 보류했다가 DB가 돌아오면 순서대로 넣는다."""
    import hongsu.db as db
    from hongsu import storage
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://x")
    monkeypatch.setattr(storage, "_pending", __import__("collections").deque(maxlen=5000))
    saved, down = [], {"v": True}

    def insert(row):
        if down["v"]:
            raise ConnectionError("db down")
        saved.append(row["answer_id"])
    monkeypatch.setattr(db, "insert_rv2", insert)
    monkeypatch.setattr(db, "insert_rv2_if_absent", insert)   # 보류 행은 같은 answer_id면 한 번만 넣는 쪽으로
    monkeypatch.setattr(db, "check", lambda: {"ok": not down["v"], "backend": "postgres"})
    ids = [env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ""}).get_json()["answer_id"]
           for _ in range(3)]
    assert saved == [] and storage.pending_count() == 3
    h = env.client.get("/health?deep=1").get_json()["checks"]["db"]
    assert h["ok"] is False and h["pending"] == 3
    down["v"] = False
    h = env.client.get("/health?deep=1").get_json()["checks"]["db"]   # DB 복구 → health가 밀린 행을 넣음
    assert h["ok"] is True and h["pending"] == 0 and saved == ids
    new = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ""}).get_json()["answer_id"]
    assert saved == ids + [new]


# /lesson_events (학생 화면 수업 이벤트)
HINT_EVENT = {"student_id": "S01", "problem_id": "INV-R-03", "attempt": 1, "event": "hint_used",
              "answer_id": "a1", "ts": "2026-12-08T01:02:03.000Z", "client": "student.html@field-1", "code": "R5"}


def test_lesson_event_saved_with_full_payload(env, monkeypatch):
    import hongsu.db as db
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://x")
    saved = []
    monkeypatch.setattr(db, "insert_event", lambda row: saved.append(row))
    r = env.client.post("/lesson_events", json=HINT_EVENT)
    assert r.status_code == 200 and r.get_json()["saved"] is True
    row = saved[0]
    assert (row["student_id"], row["problem_id"], row["attempt"], row["event"], row["client_ts"]) == \
        ("S01", "INV-R-03", 1, "hint_used", "2026-12-08T01:02:03.000Z")
    assert row["payload"]["code"] == "R5" and "mock" not in row   # extra 키는 payload에 그대로
    env.client.post("/lesson_events", json=dict(HINT_EVENT, event="grade_shown", result_status="abstain"))
    env.client.post("/lesson_events", json=dict(HINT_EVENT, event="problem_start", attempt=2, retry_reason="incomplete"))
    assert (saved[1]["result_status"], saved[2]["retry_reason"]) == ("abstain", "incomplete")
    assert set(row) <= set(db.EVENT_COLUMNS)


def test_lesson_event_rejects_bad_input(env):
    c = env.client
    assert c.post("/lesson_events", json={"student_id": "S01"}).status_code == 400            # event 없음
    assert c.post("/lesson_events", json={"event": "Hint Used!"}).status_code == 400         # 형식
    assert c.post("/lesson_events", json={"event": "hint_used", "attempt": "x"}).status_code == 400
    big = dict(HINT_EVENT, submitted=["x" * 70000])
    assert c.post("/lesson_events", json=big).status_code == 400                            # 본문 상한
    assert c.post("/lesson_events", data="nope").status_code == 400


def test_lesson_event_without_db_is_logged_not_failed(env, monkeypatch):
    import hongsu.db as db
    monkeypatch.setattr(db, "DATABASE_URL", "")
    r = env.client.post("/lesson_events", json=HINT_EVENT)
    assert r.status_code == 200 and r.get_json() == {"success": True, "saved": False,
                                                    "request_id": r.get_json()["request_id"]}


def test_failed_event_saves_are_kept_and_retried_in_order(env, monkeypatch):
    import hongsu.db as db
    from hongsu import storage
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://x")
    saved, down = [], {"v": True}

    def insert(row):
        if down["v"]:
            raise ConnectionError("db down")
        saved.append(row["event"])
    monkeypatch.setattr(db, "insert_event", insert)
    monkeypatch.setattr(db, "check", lambda: {"ok": not down["v"], "backend": "postgres"})
    for ev in ("problem_start", "grade_shown", "hint_used"):
        assert env.client.post("/lesson_events", json=dict(HINT_EVENT, event=ev)).get_json()["saved"] is False
    assert saved == [] and storage.event_pending_count() == 3
    h = env.client.get("/health?deep=1").get_json()["checks"]["db"]
    assert h["ok"] is False and h["events_pending"] == 3
    down["v"] = False
    h = env.client.get("/health?deep=1").get_json()["checks"]["db"]
    assert h["ok"] is True and h["events_pending"] == 0 and saved == ["problem_start", "grade_shown", "hint_used"]
    env.client.post("/lesson_events", json=dict(HINT_EVENT, event="problem_done"))
    assert saved[-1] == "problem_done"


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="실제 PostgreSQL이 있을 때만 (TEST_DATABASE_URL)")
def test_postgres_lesson_events_roundtrip(env, monkeypatch):
    """빈 DB에 lesson_events를 만들고, 본문(한글, 배열 포함)이 payload에 그대로 들어가는지."""
    import psycopg
    import hongsu.db as db
    url = os.environ["TEST_DATABASE_URL"]
    with psycopg.connect(url) as conn:
        conn.execute("DROP TABLE IF EXISTS lesson_events")
    monkeypatch.setattr(db, "DATABASE_URL", url)
    monkeypatch.setattr(db, "_events_ready", False)
    ev = dict(HINT_EVENT, event="lines_edited", ocr_original=["f(1)=3", "답 3"], submitted=["f(3)=1", "답 3"])
    assert env.client.post("/lesson_events", json=ev).get_json()["saved"] is True
    env.client.post("/lesson_events", json={"event": "lesson_start", "student_id": "S01"})   # 문항, 차수 없는 이벤트
    with psycopg.connect(url) as conn:
        rows = conn.execute("SELECT event, attempt, problem_id, payload FROM lesson_events ORDER BY id").fetchall()
    assert rows[0][0] == "lines_edited" and rows[0][1] == 1 and rows[0][3]["submitted"] == ["f(3)=1", "답 3"]
    assert rows[1][:3] == ("lesson_start", None, None)


def test_justification_reason_is_returned_and_saved(env, monkeypatch):
    """justification_reason 저장"""
    import hongsu.db as db
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://x")
    saved = []
    monkeypatch.setattr(db, "insert_rv2", lambda row: saved.append(row))
    res = good()
    res["justification_reason"] = "f(1)=3을 읽기만 하고 조건 설명이 없어 J0"
    res["lines"].append({"no": 3, "student_text": "f^(-1)(1)=1/3", "judgment": "wrong", "code": None,
                         "quote": "f^(-1)(1)=1/3", "reason": "역수로 읽음"})
    res["other_code_candidates"] = [{"code": "R10", "line": 3, "reason": "f⁻¹을 1/f로 읽음"}]
    env.claude.result = res
    d = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER}).get_json()
    assert d["justification_reason"] == res["justification_reason"]
    assert saved[0]["justification_reason"] == res["justification_reason"]
    assert saved[0]["other_code_candidates"] == d["other_code_candidates"] == [{"code": "R10", "line": 3, "reason": "f⁻¹을 1/f로 읽음"}]
    assert "justification_reason" in db.RV2_COLUMNS


# 손글씨 원본 이미지 (ocr_images)
PNG = base64.b64encode(b"\x89PNG\r\n\x1a\nfake-handwriting").decode()


def test_ocr_saves_original_image_with_results(env, monkeypatch):
    import hashlib
    import hongsu.db as db
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://x")
    saved = []
    monkeypatch.setattr(db, "insert_ocr", lambda row: saved.append(row))
    d = env.client.post("/ocr", json={"image": PNG, "mime_type": "image/jpeg", "student_id": "S01",
                                      "problem_id": "INV-R-01", "attempt": 2}).get_json()
    assert d["success"] and d["image_saved"] is True and d["ocr_id"] == saved[0]["ocr_id"]
    row = saved[0]
    assert row["image"] == base64.b64decode(PNG) and row["image_bytes"] == len(row["image"])
    assert row["image_sha256"] == hashlib.sha256(row["image"]).hexdigest()
    assert (row["student_id"], row["problem_id"], row["attempt"]) == ("S01", "INV-R-01", 2)
    assert row["gemini_steps"] == d["steps"] and "mathpix_raw" not in row
    assert set(row) <= set(db.OCR_COLUMNS)


def test_ocr_image_kept_when_recognition_fails(env, monkeypatch):
    import hongsu.db as db
    from hongsu import ocr as ocr_service
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://x")
    saved = []
    monkeypatch.setattr(db, "insert_ocr", lambda row: saved.append(row))

    def boom(*a, **k):
        raise RuntimeError("engine down")
    monkeypatch.setattr(ocr_service, "call_gemini_ocr", boom)
    r = env.client.post("/ocr", json={"image": PNG})
    assert r.status_code == 500 and saved and saved[0]["error"].startswith("RuntimeError")
    assert saved[0]["image"] == base64.b64decode(PNG) and r.get_json()["ocr_id"] == saved[0]["ocr_id"]


def test_ocr_image_held_while_db_down(env, monkeypatch):
    import hongsu.db as db
    from hongsu import storage
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://x")
    saved, down = [], {"v": True}

    def insert(row):
        if down["v"]:
            raise ConnectionError("db down")
        saved.append(row["ocr_id"])
    monkeypatch.setattr(db, "insert_ocr", insert)
    monkeypatch.setattr(db, "check", lambda: {"ok": not down["v"], "backend": "postgres"})
    ids = [env.client.post("/ocr", json={"image": PNG}).get_json()["ocr_id"] for _ in range(2)]
    assert storage.ocr_pending_count() == 2
    assert env.client.get("/health?deep=1").get_json()["checks"]["db"]["ocr_pending"] == 2
    down["v"] = False
    h = env.client.get("/health?deep=1").get_json()["checks"]["db"]
    assert h["ok"] is True and h["ocr_pending"] == 0 and saved == ids


def test_ocr_rejects_non_base64(env):
    assert env.client.post("/ocr", json={"image": "a"}).status_code == 400


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="실제 PostgreSQL이 있을 때만 (TEST_DATABASE_URL)")
def test_postgres_ocr_image_roundtrip(env, monkeypatch):
    """이미지 바이트가 bytea로 그대로 들어가고 다시 꺼내도 같은지."""
    import psycopg
    import hongsu.db as db
    url = os.environ["TEST_DATABASE_URL"]
    with psycopg.connect(url) as conn:
        conn.execute("DROP TABLE IF EXISTS ocr_images")
    monkeypatch.setattr(db, "DATABASE_URL", url)
    monkeypatch.setattr(db, "_ocr_ready", False)
    d = env.client.post("/ocr", json={"image": PNG, "student_id": "S01", "problem_id": "INV-R-01", "attempt": 1}).get_json()
    assert d["image_saved"] is True
    with psycopg.connect(url) as conn:
        img, steps = conn.execute("SELECT image, gemini_steps FROM ocr_images WHERE ocr_id = %s", [d["ocr_id"]]).fetchone()
    assert bytes(img) == base64.b64decode(PNG) and steps == d["steps"]


# 기록이 빠지지 않게: 태블릿 재전송과 중복 방지


def test_grade_response_says_whether_db_saved(env, monkeypatch):
    """/grade 응답의 saved: DB에 실제로 들어갔을 때만 true. false면 태블릿이 grade_record로 다시 보낸다."""
    import hongsu.db as db
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://x")
    monkeypatch.setattr(db, "insert_rv2", lambda row: None)
    j = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER}).get_json()
    assert j["saved"] is True and j["answer_text"] == ANSWER

    def down(row):
        raise RuntimeError("db down")
    monkeypatch.setattr(db, "insert_rv2", down)
    j = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER}).get_json()
    assert j["success"] and j["saved"] is False


def test_event_batch_reports_saved_per_event(env, monkeypatch):
    import hongsu.db as db
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://x")
    saved = []
    monkeypatch.setattr(db, "insert_event", lambda row: saved.append(row))
    evs = [dict(HINT_EVENT, event_id="e-1"), dict(HINT_EVENT, event="problem_done", event_id="e-2"),
           {"event": "Bad Name", "event_id": "e-3"}]
    j = env.client.post("/lesson_events", json={"events": evs}).get_json()
    assert [(r["event_id"], r["saved"]) for r in j["results"]] == [("e-1", True), ("e-2", True), ("e-3", False)]
    assert "rejected" in j["results"][2]
    assert [r["event_id"] for r in saved] == ["e-1", "e-2"]


def test_grade_record_event_also_saves_ai_result(env, monkeypatch):
    """서버가 DB에 못 넣은 채점 결과를 태블릿이 grade_record로 다시 보내면 gradings에도 넣는다."""
    import hongsu.db as db
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://x")
    monkeypatch.setattr(db, "insert_event", lambda row: None)
    got = []
    monkeypatch.setattr(db, "insert_rv2_if_absent", lambda row: got.append(row) or True)
    grade = {"answer_id": "A-1", "problem_id": "INV-R-01", "lines": [{"no": 1, "judgment": "wrong", "code": "R8"}],
             "main_error_code": "R8", "justification_level": "J1", "answer_text": ANSWER}
    ev = dict(HINT_EVENT, event="grade_record", answer_id="A-1", event_id="e-9", grade=grade)
    assert env.client.post("/lesson_events", json={"events": [ev]}).get_json()["results"][0]["saved"] is True
    assert got[0]["answer_id"] == "A-1" and got[0]["main_error_code"] == "R8" and got[0]["student_id"] == "S01"
    assert "raw_responses" not in got[0]

    def down(row):
        raise RuntimeError("db down")
    monkeypatch.setattr(db, "insert_rv2_if_absent", down)
    assert env.client.post("/lesson_events", json={"events": [ev]}).get_json()["results"][0]["saved"] is False


def test_ocr_image_resend_saves_image_once_by_id(env, monkeypatch):
    import hongsu.db as db
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://x")
    saved = []
    monkeypatch.setattr(db, "insert_ocr", lambda row: saved.append(row))
    body = {"ocr_id": "abcdef0123456789", "image": PNG, "student_id": "S01", "problem_id": "INV-R-G1",
            "attempt": 1, "steps": [{"index": 1, "text": "x"}], "note": "image_saved=false"}
    j = env.client.post("/ocr_image", json=body).get_json()
    assert j["saved"] is True and saved[0]["ocr_id"] == "abcdef0123456789"
    assert saved[0]["image"] == base64.b64decode(PNG) and saved[0]["gemini_steps"] == body["steps"]
    assert saved[0]["error"].startswith("태블릿 재전송")
    assert env.client.post("/ocr_image", json=dict(body, ocr_id="../x")).status_code == 400


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="실제 PostgreSQL이 있을 때만 (TEST_DATABASE_URL)")
def test_postgres_resends_are_stored_once(env, monkeypatch):
    """같은 event_id, ocr_id, answer_id를 여러 번 보내도 한 행만. 매번 저장된 것으로 답한다."""
    import psycopg
    import hongsu.db as db
    url = os.environ["TEST_DATABASE_URL"]
    with psycopg.connect(url) as conn:
        for t in ("lesson_events", "ocr_images", "rv2_gradings", "gradings"):
            conn.execute(f"DROP TABLE IF EXISTS {t}")
    monkeypatch.setattr(db, "DATABASE_URL", url)
    for flag in ("_ready", "_events_ready", "_ocr_ready"):
        monkeypatch.setattr(db, flag, False)
    ev = dict(HINT_EVENT, event_id="same-1")
    for _ in range(3):
        assert env.client.post("/lesson_events", json={"events": [ev]}).get_json()["results"][0]["saved"] is True
    env.client.post("/lesson_events", json=dict(HINT_EVENT))            # 번호 없는 옛 이벤트는 그대로 쌓인다
    env.client.post("/lesson_events", json=dict(HINT_EVENT))
    body = {"ocr_id": "ocr-same-0001", "image": PNG, "student_id": "S01"}
    for _ in range(2):
        assert env.client.post("/ocr_image", json=body).get_json()["saved"] is True
    g = env.client.post("/grade", json={"problem_id": "INV-R-01", "solution_text": ANSWER}).get_json()
    rec = dict(HINT_EVENT, event="grade_record", answer_id=g["answer_id"], event_id="rec-1", grade=g)
    assert env.client.post("/lesson_events", json={"events": [rec]}).get_json()["results"][0]["saved"] is True
    rec2 = dict(rec, event_id="rec-2", answer_id="A-only-on-tablet", grade=dict(g, answer_id="A-only-on-tablet"))
    assert env.client.post("/lesson_events", json={"events": [rec2]}).get_json()["results"][0]["saved"] is True
    with psycopg.connect(url) as conn:
        n_same = conn.execute("SELECT count(*) FROM lesson_events WHERE event_id='same-1'").fetchone()[0]
        n_old = conn.execute("SELECT count(*) FROM lesson_events WHERE event_id IS NULL").fetchone()[0]
        n_img = conn.execute("SELECT count(*) FROM ocr_images WHERE ocr_id='ocr-same-0001'").fetchone()[0]
        n_g = conn.execute("SELECT count(*) FROM gradings WHERE answer_id=%s", [g["answer_id"]]).fetchone()[0]
        t = conn.execute("SELECT main_error_code, lines->1->>'code', raw_responses IS NULL FROM gradings "
                         "WHERE answer_id='A-only-on-tablet'").fetchone()
    assert (n_same, n_old, n_img, n_g) == (1, 2, 1, 1)
    assert t == ("R8", "R8", True)
    # 서버 보류 행(응답 원문 있음)이 나중에 들어오면 원문만 채운다
    db.insert_rv2_if_absent({"answer_id": "A-only-on-tablet", "raw_responses": [{"x": 1}], "main_error_code": "R1"})
    with psycopg.connect(url) as conn:
        r = conn.execute("SELECT count(*), max(main_error_code), bool_and(raw_responses IS NOT NULL) FROM gradings "
                         "WHERE answer_id='A-only-on-tablet'").fetchone()
    assert r == (1, "R8", True)


# /student_id
def test_student_id_assigns_in_order_and_repeats_for_same_temp_id(env):
    c = env.client
    a = c.post("/student_id", json={"temp_id": "T-AAAAAA1111"}).get_json()
    b = c.post("/student_id", json={"temp_id": "T-BBBBBB2222"}).get_json()
    assert (a["student_id"], b["student_id"]) == ("S001", "S002")
    again = c.post("/student_id", json={"temp_id": "T-AAAAAA1111", "offline": True}).get_json()
    assert again["student_id"] == "S001"   # 같은 임시 번호로 다시 물으면 같은 번호
    assert c.post("/student_id", json={"temp_id": "bad"}).status_code == 400
    assert c.post("/student_id", json={}).status_code == 400


def test_student_id_db_failure_returns_503(env, monkeypatch):
    import hongsu.db as db
    monkeypatch.setattr(db, "DATABASE_URL", "postgresql://x")
    def boom(*a, **k):
        raise RuntimeError("db down")
    monkeypatch.setattr(db, "assign_student_id", boom)
    r = env.client.post("/student_id", json={"temp_id": "T-CCCCCC3333"})
    assert r.status_code == 503 and r.get_json()["temp_id"] == "T-CCCCCC3333"


def test_student_id_format():
    import hongsu.db as db
    assert [db.format_student_id(n) for n in (1, 42, 999, 1000)] == ["S001", "S042", "S999", "S1000"]


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="실제 PostgreSQL이 있을 때만 (TEST_DATABASE_URL)")
def test_postgres_migrates_old_tables(env, monkeypatch):
    """12/7 이전 DB(rv2_gradings.attempt_count, lesson_events.client_ts text)를 데이터 그대로 옮긴다."""
    import psycopg
    import hongsu.db as db
    url = os.environ["TEST_DATABASE_URL"]
    with psycopg.connect(url) as conn:
        conn.execute("DROP TABLE IF EXISTS rv2_gradings, gradings, lesson_events")
        conn.execute("CREATE TABLE rv2_gradings (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
                     "created_at timestamptz NOT NULL DEFAULT now(), answer_id text, attempt_count integer, "
                     "problem_id text, student_id text)")
        conn.execute("CREATE INDEX rv2_gradings_problem_idx ON rv2_gradings (problem_id)")
        conn.execute("INSERT INTO rv2_gradings (answer_id, attempt_count) VALUES ('A-old', 2)")
        conn.execute("CREATE TABLE lesson_events (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
                     "created_at timestamptz NOT NULL DEFAULT now(), event text, client_ts text, event_id text, mock text)")
        conn.execute("INSERT INTO lesson_events (event, client_ts, event_id) VALUES "
                     "('a', '2026-12-08T01:02:03.000Z', 'e1'), ('b', 'garbage', 'e2')")
    monkeypatch.setattr(db, "DATABASE_URL", url)
    for flag in ("_ready", "_events_ready"):
        monkeypatch.setattr(db, flag, False)
    db.ensure_table()
    db.ensure_events_table()
    db.insert_rv2({"answer_id": "A-new", "attempt_count": 1})
    db.insert_rv2({"answer_id": "A-new", "attempt_count": 1})
    db.insert_event({"event": "c", "client_ts": "2026-12-08T01:02:04.000Z", "event_id": "e3"})
    with psycopg.connect(url) as conn:
        assert conn.execute("SELECT to_regclass('rv2_gradings')").fetchone()[0] is None
        g = conn.execute("SELECT answer_id, attempt FROM gradings ORDER BY id").fetchall()
        assert g == [("A-old", 2), ("A-new", 1)]
        ev = conn.execute("SELECT event, client_ts IS NULL, to_char(client_ts AT TIME ZONE 'UTC', 'HH24:MI:SS') "
                          "FROM lesson_events ORDER BY id").fetchall()
        assert ev == [("a", False, "01:02:03"), ("b", True, None), ("c", False, "01:02:04")]
        t = conn.execute("SELECT data_type FROM information_schema.columns "
                         "WHERE table_name = 'lesson_events' AND column_name = 'client_ts'").fetchone()[0]
        assert t == "timestamp with time zone"
        assert conn.execute("SELECT count(*) FROM information_schema.columns "
                            "WHERE table_name = 'lesson_events' AND column_name = 'mock'").fetchone()[0] == 0
        idx = {r[0] for r in conn.execute("SELECT indexname FROM pg_indexes WHERE tablename = 'gradings'")}
        assert idx == {"gradings_pkey", "gradings_problem_idx", "gradings_student_idx", "gradings_created_idx",
                       "gradings_answer_id_idx"}
