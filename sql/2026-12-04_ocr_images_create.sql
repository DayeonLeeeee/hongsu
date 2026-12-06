-- ocr_images: /ocr에 들어온 손글씨 원본 이미지와 인식 결과 (교수님 요청: 원본 이미지 보관)
-- Railway Postgres(DATABASE_URL)는 첫 OCR 때 hongsu/db.py가 자동으로 만든다. 이 파일은 구조 참고용.

CREATE TABLE IF NOT EXISTS ocr_images (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  created_at timestamptz NOT NULL DEFAULT now(),
  ocr_id text,          -- /ocr 응답의 ocr_id. lesson_events의 lines_edited payload.ocr_id와 이어짐
  student_id text,
  problem_id text,
  attempt integer,
  mime_type text,
  image bytea,          -- 필기판 원본 (JPEG)
  image_bytes integer,
  image_sha256 text,
  gemini_steps jsonb,   -- 줄별 인식 결과 (화면에 처음 보인 줄)
  mathpix_raw text,     -- Mathpix 결과 (참고)
  cost_usd numeric,     -- 이 인식 호출 비용
  error text,           -- 인식이 실패했으면 이유 (이미지는 그래도 저장)
  request_id text,
  git_commit text
);
CREATE UNIQUE INDEX IF NOT EXISTS ocr_images_ocr_id_idx ON ocr_images (ocr_id);
CREATE INDEX IF NOT EXISTS ocr_images_student_idx ON ocr_images (student_id, problem_id, attempt);

-- 이미지 파일로 꺼내기 예 (psql):
-- \copy (SELECT encode(image, 'base64') FROM ocr_images WHERE ocr_id = '...') TO 'img.b64'
