---
status: accepted
date: 2026-12-28
decision-makers: CleverAIFox
---

# 화면의 기본은 shadcn/ui(Base UI, Luma)와 여우 테마

## 맥락과 문제

brand 2판(ADR-0012의 테마 위계)은 화면 코드가 `--c-` 컴포넌트 토큰만 읽고, 글씨는 15px 이상이며, 글꼴은 IBM Plex Sans KR이라고 정했다. 화면 부품은 저장소마다 손으로 만들었다.

사용자는 ptah의 시안 「Ptah 앱 시안」과 화면 ADR(ptah ADR-0012)을 승인했다(2026-12-28). 이 결정은 brand와 다르다.
- 부품: shadcn/ui(Base UI 기반 Luma 스타일)
- 글씨 크기: 본문 14px, 작은 글씨 12~13px
- 글꼴: Pretendard
- 둥글기: `--radius` .625rem 바탕

사용자는 이것을 모든 화면의 기본으로 넓히라고 지시했다(aind#157, 사용자 지시 2026-12-28).

## 결정 동인

- 부품은 직접 만들지 않고 검증된 것을 받아 쓴다(ptah ADR-0012와 같다).
- 색과 크기의 원본은 `brand/tokens.json` 한 곳이다.
- 저장소는 대표색만 덮어쓴다(ADR-0012의 테마 위계).
- 밝은 테마와 어두운 테마 모두 글자 대비 4.5:1 이상을 커밋 때 잰다.
- 글꼴은 앱에 넣는다. CDN을 쓰지 않는다.

## 고려한 선택지

- brand 2판을 그대로 두고 ptah만 예외로 둔다.
- 시안을 모든 화면의 기본으로 한다. 템플릿 node 층이 테마와 대비 검사와 깔기 버튼을 준다.

## 결정

선택: "시안을 모든 화면의 기본으로". 이유: 사용자 지시다(aind#157).

- **테마 파일:** `brand/tokens.json`에 `theme`(shadcn 의미 변수, 밝은·어두운 테마의 oklch 값)을 둔다.
  - `brand/build.py`가 이 값으로 템플릿 node 층의 `src/fox-theme.css`를 만든다.
  - 템플릿이 관리하는 파일이라 갱신 때 덮어쓴다.
- **저장소의 몫:** `src/index.css`가 `fox-theme.css`를 불러오고 `--primary`, `--primary-foreground`, `--ring`만 덮어쓴다.
- **깔기:** `just ui-init`가 공식 CLI(`shadcn@4.24.1 init --base base --preset luma`)를 부르고 Pretendard를 의존성으로 넣는다.
  - `package.json`이 없으면 Vite 틀로 만든다. 템플릿이 Biome를 쓰므로 ESLint와 Prettier는 뺀다.
  - 저장소가 이미 쓴 `index.css`는 덮지 않는다.
- **대비:** 템플릿의 `scripts/theme_contrast.py`가 pre-commit 훅(theme-contrast)으로 잰다.
  - 대상은 화면 코드와 부품이 쓰는 29쌍이다(ptah 시험에서 옮김).
  - `fox-theme.css` 위에 저장소의 덮어쓴 값을 얹어 잰다.
  - brand 빌드도 같은 스크립트로 잰다.
- **brand 값:**
  - 글꼴: Pretendard
  - 크기: 본문 14px, 작은 글씨 13px, 가장 작은 글씨 12px
  - 둥글기: 기준 .625rem. 카드와 버튼은 Luma 부품처럼 2.6배, 입력 칸은 2.2배
  - 15px 하한 규칙은 이 값으로 바꾼다.
- `--c-` 세 층 토큰(`tokens.css`)은 shadcn을 쓰지 않는 화면과 로고 생성에 남긴다.

### 결과

- 좋은 점: 새 화면이 같은 부품과 같은 테마로 시작한다. 접근성(키보드, 초점, 역할)을 부품이 갖는다.
- 좋은 점: 대표색을 바꿔도 대비 검사가 커밋 때 막는다.
- 나쁜 점: node 층의 의존성이 는다(Tailwind 4, Base UI, shadcn 부품, Pretendard).
- 시안에 없던 성공 색(`success`, 초록)을 더했다(사용자 지시 2026-12-28). 밝은 테마 `oklch(0.5 0.12 150)`, 어두운 테마 `oklch(0.78 0.14 152)`이다. 성공도 ✓ 기호와 글을 함께 적는다.
- 나쁜 점: 14px 본문은 brand 2판의 "어두운 화면에서 15px 이상" 판단을 되돌린다(사용자 결정).

### 확인 방법

- `tests/test_brand.py`: `fox-theme.css`가 `tokens.json`에서 만든 것과 같고, 대비 68개(34쌍 × 두 테마)가 모두 4.5:1 이상이다.
- `tests/test_ui_theme.py`: node 층에 테마, 훅, 버튼이 생긴다. 낮은 대비의 대표색은 막힌다. `ui-init`의 세 길(새 프로젝트, CLI 없음, 이미 깐 저장소)을 확인한다.
- 진짜 CLI로 깐 앱과 brand 2판 미리 보기를 밝은·어두운 화면에서 찍어 비교했다(aind#157 PR).

## 선택지별 장단점

### brand 2판 유지, ptah만 예외

- 좋음: 바꿀 것이 없다.
- 나쁨: 사용자 지시와 다르다. 저장소마다 화면이 갈라진다.

### 시안을 기본으로

- 좋음: 승인된 시안 하나로 모인다. 테마와 대비 검사를 템플릿이 퍼뜨린다.
- 나쁨: 의존성이 는다. brand 문서와 토큰을 다시 써야 한다.

## 추가 정보

- 근거: ptah ADR-0012(accepted 2026-12-28), aind#157(사용자 지시).
- 근거 노트: [shadcn ui 테마 토큰(shadcn)](https://github.com/CleverAIFox/vault/blob/main/60-sources/shadcn%20ui%20%ED%85%8C%EB%A7%88%20%ED%86%A0%ED%81%B0%28shadcn%29.md)
- 공식 CLI의 프리셋과 기반 이름(`luma`, `base`)은 `shadcn@4.24.1 init --help`와 실제 실행으로 확인했다. 문서 주소는 「확인 필요」다(ptah ADR-0012와 같다).
- ADR-0012(테마 위계)는 그대로 둔다. 공통과 프로젝트의 몫은 같고, 공통의 값과 화면 부품만 바뀐다.

## 면접 한 문장

승인된 시안의 테마를 brand 토큰 한 곳에서 만들어 템플릿으로 퍼뜨리고, 저장소는 대표색만 덮어쓰며, 글자 대비는 커밋 때마다 잰다.
