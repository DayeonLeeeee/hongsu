---
name: Hongik수학 (홍수)
description: 칠판 판서 — 진초록 판 위에 문제를 적고, 흰 연습장에서 한 줄씩 짚어 주는 AI 수학 풀이 진단
colors:
  board: "#1E3B34"
  board-line: "#2C4C44"
  board-edge: "#18302A"
  chalk: "#ECEDE4"
  chalk-dim: "#A9B5AC"
  chalk-yellow: "#F2D35B"
  chalk-pink: "#EE7B6A"
  pink-ink: "#AD4535"
  wrong-wash: "#FDF1EE"
  paper: "#FFFFFF"
  ink: "#1B2622"
  ink-soft: "#5E6B66"
  ink-dim: "#6A7570"
  rule: "#E7E9E3"
typography:
  display:
    fontFamily: "Tuktakpotato, Pretendard, -apple-system, 'Apple SD Gothic Neo', sans-serif"
    fontSize: "76px"
    fontWeight: 400
    lineHeight: 1.15
    letterSpacing: "0"
  display-numeral:
    fontFamily: "Tuktakpotato, Pretendard, sans-serif"
    fontSize: "124px"
    fontWeight: 400
    lineHeight: 0.86
    letterSpacing: "0"
  numeral:
    fontFamily: "Pretendard, -apple-system, 'Apple SD Gothic Neo', sans-serif"
    fontSize: "112px"
    fontWeight: 800
    lineHeight: 0.9
    letterSpacing: "-0.04em"
    fontFeature: "tnum"
  headline:
    fontFamily: "Tuktakpotato, Pretendard, sans-serif"
    fontSize: "44px"
    fontWeight: 400
    lineHeight: 1.25
    letterSpacing: "0"
  statement:
    fontFamily: "Pretendard, -apple-system, 'Apple SD Gothic Neo', sans-serif"
    fontSize: "27px"
    fontWeight: 500
    lineHeight: 1.75
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Pretendard, -apple-system, 'Apple SD Gothic Neo', sans-serif"
    fontSize: "23px"
    fontWeight: 500
    lineHeight: 1.5
    letterSpacing: "-0.01em"
  body-strong:
    fontFamily: "Pretendard, -apple-system, 'Apple SD Gothic Neo', sans-serif"
    fontSize: "24px"
    fontWeight: 700
    lineHeight: 1.6
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Pretendard, -apple-system, 'Apple SD Gothic Neo', sans-serif"
    fontSize: "18px"
    fontWeight: 400
    lineHeight: 1.6
    letterSpacing: "-0.01em"
  label:
    fontFamily: "Pretendard, -apple-system, 'Apple SD Gothic Neo', sans-serif"
    fontSize: "17px"
    fontWeight: 700
    lineHeight: 1.5
    letterSpacing: "-0.01em"
  button:
    fontFamily: "Pretendard, -apple-system, 'Apple SD Gothic Neo', sans-serif"
    fontSize: "24px"
    fontWeight: 800
    lineHeight: 1
    letterSpacing: "-0.01em"
rounded:
  tick: "2px"
  md: "12px"
  lg: "16px"
spacing:
  gutter: "56px"
  gutter-narrow: "24px"
  row: "12px"
  stack: "36px"
  action-gap: "16px"
components:
  button-primary:
    backgroundColor: "{colors.chalk-yellow}"
    textColor: "{colors.ink}"
    typography: "{typography.button}"
    rounded: "{rounded.lg}"
    height: "76px"
    width: "100%"
  button-primary-disabled:
    backgroundColor: "{colors.rule}"
    textColor: "{colors.ink-soft}"
  button-line:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "0 24px"
    height: "60px"
  button-text:
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    padding: "10px 0"
  field:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "0 18px"
    height: "60px"
  board:
    backgroundColor: "{colors.board}"
    textColor: "{colors.chalk}"
    padding: "0 56px 58px"
  line-row:
    textColor: "{colors.ink}"
    typography: "{typography.title}"
    padding: "12px 0"
  line-row-wrong:
    backgroundColor: "{colors.wrong-wash}"
    textColor: "{colors.ink}"
  canvas-tool:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.md}"
    padding: "0 20px"
    height: "52px"
  canvas-tool-active:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.chalk}"
---

# Design System: Hongik수학 (홍수)

## Overview

**Creative North Star: "칠판 판서 (The Chalkboard Walkthrough)"**

교실 앞 칠판에서 선생님이 풀이를 한 줄씩 짚어 주던 장면을 태블릿 세로 화면으로 옮긴 시스템이다. 화면은 두 면으로 갈린다. 위는 진초록 판으로 문제가 분필 흰색으로 적히고, 아래는 흰 연습장으로 학생의 풀이와 판정이 먹색으로 놓인다. 장식은 없고, 판과 연습장의 경계(판 아래 10px 짙은 턱)가 유일한 구조선이다.

색은 분필이 하는 일만 한다. 노란 분필은 "지금 할 일"(현재 진행 눈금, 큰 문항 번호, 하단 주 버튼)에만, 분홍 분필은 "다시 볼 줄"에만 쓴다. 글은 Pretendard 한 가족이 굵기로만 위계를 만들고, 뚝딱감자체(도트)는 장면이 바뀌는 네 순간에 한 줄씩만 나온다. 상태는 선의 종류로 말한다. 확정은 실선, 대기는 점선, 지나간 것과 영향받은 것은 흐린 글씨다.

밀도는 낮고 글은 크다(본문 줄 23px, 지문 27px, 버튼 76px). 15~16세 학생이 교사 없이 화면만 보고 다음 행동을 알아야 하기 때문이다. 흰 카드에 보라 포인트를 얹은 학습앱 화면, 이모지 말투, 게임 요소는 이 세계가 거부한 것이다.

**Key Characteristics:**
- 위 진초록 판(문제) / 아래 흰 연습장(풀이)의 두 면 구조, 판 아래 짙은 턱 한 줄
- 노랑 = 지금 할 일, 분홍 = 틀린 줄. 그 밖의 색은 모두 판·분필·먹의 중성색
- Pretendard 한 가족, 굵기 400/500/700/800로 위계. 감자체는 장면 전환 네 곳에만
- 실선 = 확정, 점선 = 대기, 흐린 글씨 = 지나감/영향
- 하단 고정 전체 폭 노란 주 버튼 하나가 화면의 다음 행동을 말한다

## Colors

진초록 판과 분필, 흰 종이와 먹. 채도 있는 색은 분필 두 자루(노랑, 분홍)뿐이다.

### Primary
- **Chalk Yellow 노란 분필** (#F2D35B): 지금 할 일. 현재 진행 눈금 칸, 판 위 큰 문항 번호, 하단 주 버튼 배경. 다른 곳에는 쓰지 않는다.

### Secondary
- **Chalk Pink 분홍 분필** (#EE7B6A): 틀린 줄의 표시 장치(왼쪽 6px 띠, 물결 밑줄, "다시 볼 줄" 앞 8px 점). 글자색으로는 쓰지 않는다.
- **Pink Ink 짙은 분홍** (#AD4535): 틀린 줄의 번호와 "다시 볼 줄" 글자. Wrong Wash 위 5.16:1을 맞추려 분홍 분필을 같은 색조에서 어둡게 내린 값이다.
- **Wrong Wash 틀린 줄 바탕** (#FDF1EE): 틀린 줄 한 행만 좌우 여백 끝까지 덮는 옅은 분홍 바탕.

### Neutral
- **Board 진초록 판** (#1E3B34): 화면 위쪽 판, 필기 화면의 문제 띠, 완료 버튼, 선택 영역 바탕, 입력칸 포커스 테두리. 브라우저 theme-color도 이 값이다.
- **Board Line 판 줄** (#2C4C44): 아직 안 푼 진행 눈금.
- **Board Edge 판 턱** (#18302A): 판 아래 10px 띠와 문제 띠 아래 4px 선. 판과 종이를 가르는 유일한 구조선.
- **Chalk 분필 흰색** (#ECEDE4): 판 위의 지문, 제목, 강조 숫자. 판 위 포커스 링.
- **Chalk Dim 흐린 분필** (#A9B5AC): 판 위 보조 글(문항 표기, 부제, "번 문제"), 지나간 진행 눈금.
- **Paper 연습장** (#FFFFFF): 아래 연습장 면, 필기 캔버스(OCR 때문에 흰 면 유지), 하단 버튼 받침.
- **Ink 먹** (#1B2622): 연습장 본문, 주 버튼 글자, 포커스 링, 선택된 도구 바탕.
- **Ink Soft 흐린 먹** (#5E6B66): 보조 설명, 줄 번호, 맞은 줄 체크, 입력칸 테두리, 비활성 글자.
- **Ink Dim 영향 줄 먹** (#6A7570): 앞 줄의 영향을 받은 줄의 글과 꼬리표. 흰 바탕 4.78:1.
- **Rule 괘선** (#E7E9E3): 줄 목록의 괘선, 도구 버튼 테두리, 비활성 주 버튼 바탕, 대기 줄의 빈 막대.

### Named Rules
**The Two Chalks Rule.** 노랑은 지금 할 일에만, 분홍은 틀린 줄에만 쓴다. 두 색 모두 장식, 제목, 링크 색으로 쓰지 않으며 한 화면에 노란 덩어리는 주 버튼 하나와 판 위 현재 표시뿐이다.

**The Darkened Ink Rule.** 분필 색을 흰 바탕 위 글자로 옮길 때는 같은 색조에서 4.5:1이 될 때까지 어둡게 내린 별도 토큰(Pink Ink, Ink Dim)을 쓴다. 분필 원색은 띠, 점, 밑줄 같은 비문자 표시에만 남는다.

## Typography

**Display Font:** 뚝딱감자체 Tuktakpotato (fallback Pretendard), 400 한 굵기
**Body Font:** Pretendard (fallback -apple-system, Apple SD Gothic Neo, Malgun Gothic, system-ui), 400/500/700/800

**Character:** 담백한 고딕 한 가족이 모든 정보를 맡고, 도트 감자체가 장면이 바뀔 때만 짧게 외친다. 감자체 줄은 짧은 반말("수고하셨습니다", "다시 시도해볼까요?"), Pretendard 안내문은 존댓말이다.

### Hierarchy
- **Display** (감자체 400, 76px / 1.15; 낮은 화면 64px, 좁은 화면 52px): 시작 화면 제목, 끝 화면 제목. 판 위 분필 흰색.
- **Display Numeral** (감자체 400, 124px / 0.86; 88px, 80px): 문항이 처음 뜰 때 판 위 큰 노란 번호. 왼쪽에서 오른쪽으로 써지듯 드러난다.
- **Numeral** (Pretendard 800, 112px / 0.9, -0.04em, 고정폭 숫자; 80px, 72px): 같은 문항 화면에 다시 돌아왔을 때의 큰 번호. 감자체는 첫 등장 한 번만이다.
- **Headline** (감자체 400, 44px / 1.25; 낮은 화면 38px): 결과 화면 머리말 한 줄. 연습장 위 먹색.
- **Statement** (Pretendard 500, 27px / 1.75, 최대 660px; 축소 판 21px 세 줄 말줄임): 판 위 문제 지문. 수식과 문장은 언제나 Pretendard다.
- **Title** (Pretendard 500, 23px / 1.5): 풀이 줄 목록의 각 줄. 빈 연습장 안내 제목은 700.
- **Body Strong** (Pretendard 700, 24px / 1.6): 결과 메시지, 해설의 정답 줄.
- **Body** (Pretendard 400, 18px / 1.6): 줄별 설명, 집중할 점, 펼친 피드백, 안내 부제.
- **Label** (Pretendard 700, 17px; 섹션 머리 20px): 글자 버튼, 섹션 이름, 판 위 문항 표기(500, 흐린 분필, 고정폭 숫자). 꼬리표는 15px.
- **Button** (Pretendard 800, 24px / 1): 하단 주 버튼.

### Named Rules
**The Four Scene Changes Rule.** 뚝딱감자체는 시작 제목, 문항의 첫 등장 번호, 결과 머리말, 끝 제목 네 곳에만 한 줄씩 쓴다. 수식, 지문, 버튼, 안내문, 문장 길이의 글에는 쓰지 않는다.

**The Weight-Only Hierarchy Rule.** Pretendard 안에서는 크기와 굵기로만 위계를 만든다. 대문자 변환, 넓은 자간, 이탤릭, 두 번째 산세리프는 쓰지 않는다. 본문 자간은 -0.01em, 숫자 표기는 고정폭이다.

## Layout

세로 800×1280 태블릿이 기준이며 본문은 최대 800px 가운데 정렬이다. 화면은 세로 흐름 하나다. 위 판(문항 화면 최소 508px, 시작 화면 620px, 약 40%), 아래 연습장(남은 높이 전부), 그리고 하단에 고정된 주 버튼 받침(위 20px, 아래 40px 이상, 안전 영역 반영). 좌우 여백은 56px 하나로 판, 연습장, 버튼이 같은 세로선에 맞는다(좁은 화면 24px).

판은 두 형태다. 문항 화면의 **큰 판**은 진행 눈금 → 문항 표기 → 큰 번호 → 지문 순으로 쌓인다. 인식 확인, 채점 중, 결과, 해설 화면은 **낮은 판**으로, 큰 번호를 숨기고 지문을 21px 세 줄로 접어 결과 줄을 위로 올린다. 시작과 끝 화면의 판은 제목을 판 아래쪽에 붙이고 위쪽을 비운다.

줄 목록은 44px 번호 칸 + 내용 칸 + 오른쪽 꼬리표의 격자이며 줄 최소 높이 66px, 위아래 괘선 1px이다. 세로 간격은 36px(구역 사이), 16~20px(구역 안), 8~12px(밀접한 쌍)로 반복된다. 연습장 아래쪽은 고정 버튼에 가리지 않게 172px을 비운다.

반응형: 높이 1100px 이하(가로 1280×800, 휴대폰)에서는 판 높이를 화면 비율(42~46dvh)로 줄이고 글 크기를 한 단계 낮추되, 입력칸과 버튼은 64px 아래로 줄이지 않고 내용이 스크롤된다. 폭 520px 이하에서는 여백이 24px로 줄고 제목과 번호가 한 단계 더 작아진다.

## Elevation & Depth

그림자가 없는 평면 시스템이다. 깊이는 두 면의 대비(진초록 판 대 흰 종이)와 판 아래 짙은 턱(10px 띠, 필기 화면 문제 띠에서는 4px 선)으로만 나타난다. 하단 고정 버튼 받침도 그림자 없이 흰 바탕으로 내용을 덮는다. 입력칸 포커스의 2px 진초록 테두리 확장이 유일한 box-shadow이며, 이는 깊이가 아니라 포커스 표시다.

### Named Rules
**The Board Ledge Rule.** 판과 종이 사이에는 그림자 대신 짙은 판 턱 한 줄을 둔다. 그 밖의 경계는 1px 괘선이나 테두리다.

## Shapes

모서리는 부드럽지만 둥글지 않다. 입력칸, 선 버튼, 도구 버튼, 풀이 미리보기는 12px, 하단 주 버튼은 16px, 진행 눈금은 4px 높이에 2px 반경의 짧은 막대다. 테두리는 1.5px(입력칸, 선 버튼, 도구), 괘선은 1px다. 상태는 선의 종류로 표시한다. 쓰기 전 풀이 미리보기와 읽는 중/채점 중 줄은 점선, 확정된 풀이와 줄은 실선이다. 틀린 줄은 세 겹(옅은 분홍 바탕 + 왼쪽 6px 분홍 띠 + 분홍 물결 밑줄)으로 색 하나에 기대지 않는다.

### Named Rules
**The Line Means State Rule.** 점선은 아직 오지 않은 것, 실선은 확정된 것, 흐린 글씨는 지나갔거나 앞 줄에 끌려간 것이다. 장식 목적의 점선은 쓰지 않는다.

## Components

### Buttons
담백하고 커다랗다. 화면마다 다음 행동은 하나다.
- **Shape:** 주 버튼 16px, 선 버튼 12px(주 버튼 옆에 놓일 때는 76px 높이, 16px 반경).
- **Primary:** 노란 분필 바탕, 먹색 Pretendard 800 24px, 높이 76px(낮은 화면 64px), 전체 폭, 하단 고정. 필요하면 24px 선 아이콘(연필 등, stroke 2.2)을 글 앞에 둔다. 문구는 동사형("풀이 쓰기", "이대로 채점하기", "고쳐 풀기", "저장하고 다음").
- **Pressed / Disabled:** 누르는 동안 밝기 0.94. 비활성은 괘선색 바탕 + 흐린 먹 글자.
- **Line (secondary):** 흰 바탕, 1.5px 먹색 테두리, 700 19px, 높이 60px. 결과 화면 "해설 보기", 고치기, 다시 시도. 비활성은 괘선색 테두리.
- **Text:** 밑줄 글자 버튼(700 17px, 밑줄 1.5px 흐린 먹, 5px 띄움). 다시 쓰기, 이어 쓰기, 결과로 돌아가기 같은 보조 이동.
- **Focus:** 모든 조작 요소에 3px 먹색 외곽선, 3px 띄움. 판 위에서는 분필 흰색.

### Inputs / Fields
- **Style:** 흰 바탕, 1.5px 흐린 먹 테두리, 12px 반경, 높이 60px, 19px. 연구 ID 칸은 76px 높이, 700 28px.
- **Focus:** 테두리가 진초록 판색으로 바뀌고 2px 진초록 링이 더해진다.
- **Help:** 칸 아래 17px 흐린 먹 존댓말 안내.

### Board (판)
문제를 적는 진초록 면. 맨 위 10칸 진행 눈금(4px 막대, 8px 간격; 현재 노랑, 지난 칸 흐린 분필, 남은 칸 판 줄), 그 아래 "문항 i / N · 차수"(17px 500, 굵은 부분만 분필 흰색), 큰 노란 번호와 "번 문제", 27px 분필 흰색 지문. 아래에 10px 판 턱. 낮은 판은 번호를 숨기고 지문을 세 줄로 접는다.

### Line List (줄 목록)
인식된 풀이와 채점 결과를 한 줄씩 놓는 괘선 목록. 각 줄은 번호(16px 700 흐린 먹, 고정폭) + 23px 500 내용. 대기 중에는 괘선이 점선이 되고 내용 자리에 14px 높이 빈 막대가 놓인다.
- **맞은 줄:** 오른쪽 22px 흐린 먹 체크 선 아이콘.
- **틀린 줄:** 행 전체를 좌우 여백 끝까지 옅은 분홍으로 덮고, 왼쪽 6px 분홍 띠, 번호는 짙은 분홍, 글 아래 2px 분홍 물결 밑줄(9px 띄움), 오른쪽에 분홍 점 + "다시 볼 줄"(15px 700 짙은 분홍).
- **영향 줄:** 글과 번호 모두 영향 줄 먹색, 오른쪽에 "n번 줄의 영향"(15px 500).

### Canvas Overlay (필기 화면)
전체 화면 흰 캔버스. 위 도구 줄은 흰 바탕에 52px 도구 버튼(1.5px 괘선 테두리, 12px), 선택된 도구는 먹 바탕 + 분필 글자, "완료"는 진초록 판 바탕. 그 아래 진초록 문제 띠(19px 두 줄 접힘, 누르면 펼침, 아래 4px 판 턱). 캔버스 자체는 OCR을 위해 언제나 흰 면이다.

### Feedback Block
결과 머리말 아래 Body Strong 메시지, 집중할 점 목록(7px 진초록 사각 점 + 18px), "자세히" 접기(18px 쉐브론, 펼치면 180도 회전).

### Motion
움직임은 두 번의 "판서"뿐이다. 문항 첫 등장 때 큰 감자체 번호가 왼쪽부터 써진다(0.52s, cubic-bezier(.16,1,.3,1)). 결과 화면에 들어오면 0.35s 뒤 틀린 줄 물결 밑줄이 왼쪽부터 그어진다(0.62s, 같은 곡선). 접기 쉐브론은 0.2s ease-out 회전. 움직임 줄이기 설정에서는 두 판서 모두 즉시 표시된다.

## Do's and Don'ts

### Do:
- **Do** 위 진초록 판(#1E3B34)에 문제를, 아래 흰 연습장(#FFFFFF)에 풀이를 둔다. 둘 사이에는 판 턱(#18302A) 한 줄만 둔다.
- **Do** 노란 분필(#F2D35B)은 현재 진행 칸, 첫 등장 큰 번호, 하단 주 버튼에만 쓴다.
- **Do** 틀린 줄은 옅은 분홍 바탕 + 왼쪽 6px 분홍 띠 + 분홍 물결 밑줄 + "다시 볼 줄" 꼬리표로, 색 하나에 기대지 않고 표시한다.
- **Do** 대기는 점선, 확정은 실선, 지나간 시도와 영향받은 줄은 흐린 글씨로 표시한다.
- **Do** 뚝딱감자체는 시작 제목, 문항 첫 등장 번호, 결과 머리말, 끝 제목에만 짧은 반말 한 줄로 쓰고, 안내문은 Pretendard 존댓말로 쓴다.
- **Do** 화면마다 하단에 전체 폭 76px 노란 주 버튼 하나로 다음 행동을 말한다.
- **Do** 분필 색을 흰 바탕 글자로 옮길 때는 4.5:1 이상으로 어둡게 내린 토큰(#AD4535, #6A7570)을 쓴다.
- **Do** 필기 캔버스는 언제나 흰 면으로 둔다.

### Don't:
- **Don't** 보라색, 그라데이션, 이모지를 쓰지 않는다.
- **Don't** 분필 질감, 손글씨 폰트, 손글씨 장식, 나무 칠판틀을 쓰지 않는다. 칠판은 평평한 색 면과 판 턱으로만 말한다.
- **Don't** 점수, 배지, 순위, 별 같은 게임 요소를 쓰지 않는다.
- **Don't** 흰 카드에 보라 포인트를 얹은 학습앱 화면이나 시험지 같은 딱딱한 표 구성을 만들지 않는다.
- **Don't** 감자체를 수식, 지문, 버튼, 문장 길이의 글에 쓰지 않는다. 인식 확인·채점 중·결과·해설의 낮은 판에는 큰 번호를 다시 띄우지 않는다.
- **Don't** 그림자로 깊이를 만들지 않는다.

## 12/1 이후 화면 변경 (참고)

- 줄 수정 화면은 줄마다 입력칸과 `삭제`, 아래 `줄 추가`, 삭제 후 `되돌리기`로 구성하고, 안내 문구는 "AI가 잘못 읽은 부분만 고쳐 주세요."이다.
- 흐린 줄에는 칩이 아니라 작은 글씨 "앞 줄 때문에 아직 보지 않았어요"를 붙인다.
- 끝 화면은 큰 제목 "수고하셨습니다"와 문항별 결과 목록이다. 목록의 판정은 색이 아니라 글자("맞았어요" / "다시 볼 곳이 있었어요")로 구분하고, 행을 누르면 기준 풀이가 펼쳐진다.
