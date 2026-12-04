-- rv2_gradings: 프롬프트 1.11 '다른 R코드 오개념' 저장용 컬럼
-- Railway Postgres(DATABASE_URL)는 서버가 시작할 때 hongsu/db.py가 자동으로 추가한다 (ADD COLUMN IF NOT EXISTS).
-- Supabase에 저장하는 경우에만 SQL Editor에서 1회 실행.

ALTER TABLE rv2_gradings ADD COLUMN IF NOT EXISTS other_code_candidates jsonb;
-- [{"code": "R10", "line": 2, "reason": "f⁻¹을 1/f로 읽음"}]  이 문항의 오류 코드가 아닌 다른 R코드 오개념. 주 코드 판정과 별개
