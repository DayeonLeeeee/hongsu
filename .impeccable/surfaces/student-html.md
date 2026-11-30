---
version: 1
slug: "student-html"
primary_target: "student.html"
related_targets: []
---

# Surface: student.html (학생 현장 화면)

Mode: Operate. 고1 학생이 갤럭시 탭 세로 + S Pen으로 역함수 서논술형 문항을 순서대로 풀고, 줄 단위 채점과 피드백을 받아 한 번 고쳐 푼다. 흐름·실험 조건·플래그는 `docs/superpowers/specs/2026-12-01-student-field-flow-design.md`가 정한다. 연구 조건이 화면 연출보다 먼저다.

Constraints: 단일 HTML, 바닐라 JS, 빌드 없음. 게임 요소(점수·배지·순위), 유치함, 시험지 같은 딱딱함, 수업 중 튀는 연출 금지. 학생 화면에 R코드·J·검토 카드 노출 금지(SHOW_DIAGNOSTICS=false 기본). 필기 캔버스는 흰 면 유지(OCR).

Memorable moment: 결과 화면에서 틀린 줄에 분홍 분필 물결 밑줄이 그어지는 순간.

## Direction contract

THESIS: 교실 앞 칠판에서 선생님이 풀이를 한 줄씩 짚어 주던 장면을 태블릿으로 옮긴다. 흰 카드에 보라 포인트를 얹은 학습앱 화면과 이모지 말투를 거부한다.

OWN-WORLD: 진초록 판(#1E3B34)이 화면 위쪽을 차지하고 그 위에 분필 흰색(#ECEDE4) 글자. 아래는 흰 연습장 면(#FFFFFF)에 먹색(#1B2622) 글자. 노란 분필(#F2D35B)은 지금 할 일(현재 문항 번호, 진행 눈금, 주 버튼)에만, 분홍 분필(#EE7B6A)은 틀린 줄에만 쓴다. 글꼴: 본문·지문·풀이·수식·버튼은 Pretendard 한 가족이고, 굵기로만 위계를 만든다. 뚝딱감자체(도트)는 장면이 바뀌는 순간 한 줄에만 '가끔' 나온다: 시작 화면 제목, 각 문항 첫 등장 때 판 위 큰 문항 번호, 결과 화면 머리말 한 줄, 끝 화면 제목. 수식이나 문장 길이의 글에는 쓰지 않는다(사용자 지정, 12/1). 감자체 줄은 짧은 외침이다(1차 오답 머리말: "다시 시도해볼까요?", 끝 화면: "수고하셨습니다", 12/1 시안 피드백으로 존댓말 질문형). 2차 결과에는 머리말과 안내 문구를 두지 않는다. Pretendard 안내문은 담백한 존댓말이다. 상태 표기: 확정은 실선, 대기는 점선, 지나간 시도는 흐린 글씨. 틀린 줄은 색 + 물결 밑줄 + 왼쪽 띠. 분필 질감, 손글씨 폰트, 나무틀은 쓰지 않는다.

STORY: 학생은 연구 ID로 시작해 판서된 문제를 읽고 아래 연습장에 쓴다. 인식을 확인하고 채점을 받는다. 어느 줄을 다시 볼지 알게 되고, 한 번 고쳐 쓴 뒤 저장하고 다음 문항으로 넘어가 끝 화면에 닿는다.

FIRST VIEWPORT: 800×1280 세로. 위쪽 약 40%가 진초록 판이다: 맨 위에 10칸 진행 눈금(현재 칸 노랑), 그 아래 '문항 i / N · 차수', 큰 노란 문항 번호(약 112px, 뚝딱감자체), 분필 흰색 지문(27px). 아래 흰 연습장: 풀이 미리보기 또는 인식된 줄 목록. 하단 고정 전체 폭 노란 주 버튼(76px): 풀이 쓰기 / 이대로 채점하기 / 고쳐 풀기 / 저장하고 다음. 결과·해설 화면은 큰 번호 없이 낮은 판(compact board)을 쓴다. 문항 번호가 감자체 첫 등장 직후 다른 글꼴로 다시 크게 나오지 않게 하고, 결과 줄을 위로 올리기 위해서다(finish review 12/1).

FORM: 칠판 판서. 내 후보 목록의 6번째(추첨 배정). seed:1f96901343a91664

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
