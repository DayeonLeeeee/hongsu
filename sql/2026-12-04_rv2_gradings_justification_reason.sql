-- rv2_gradings: 프롬프트 1.9(J 판정 근거 칸) 저장용 컬럼
-- Railway Postgres(DATABASE_URL)는 서버가 시작할 때 hongsu/db.py가 자동으로 추가한다 (ADD COLUMN IF NOT EXISTS).
-- Supabase에 저장하는 경우에만 SQL Editor에서 1회 실행.

ALTER TABLE rv2_gradings ADD COLUMN IF NOT EXISTS justification_reason text;  -- J를 그렇게 판정한 근거 한 문장
