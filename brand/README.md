# 여우 브랜드 2판

모든 개인 프로젝트가 같이 쓰는 로고와 테마다. 색은 `tokens.json` 한 곳에서만 고친다.

© 2026 CleverAIFox

로고와 캐릭터(`logo/`, `icon/`, `glyphs.py`, `build.py`)는 MIT에서 제외하고 모든 권리를 보유한다. `tokens.json`과 `tokens.css`는 MIT다. 자세한 내용은 [LICENSE](LICENSE).

## 파일

| 파일 | 용도 |
|---|---|
| `tokens.json` | 색, 글꼴, 크기, 둥글기, shadcn/ui 화면 테마(`theme`)의 원본 |
| `tokens.css` | 웹에서 불러 쓰는 CSS 변수. 자동 생성 |
| `../template/…/src/fox-theme.css` | shadcn/ui 화면의 여우 테마. 자동 생성. 템플릿 node 층이 준다 |
| `glyphs.py` | 여우가 품는 물건 |
| `build.py` | 대비를 검사하고 위 파일을 만든다 |
| `preview.html` | 밝은 화면과 어두운 화면 미리 보기 |
| `logo/<이름>-light.svg`, `-dark.svg` | 로고. 64px보다 클 때 |
| `logo/<이름>-*-happy.svg` | 웃는 표정. 저장 완료 화면 |
| `logo/<이름>-*-mini.svg` | 귀 달린 물건. 브라우저 탭 |
| `logo/fox-face-*.svg` | 얼굴만. 작은 자리 |
| `logo/aind-bot.svg`, `icon/aind-bot-1024.png` | AIND-Bot(Renovate를 돌리는 GitHub App) |
| `logo/cleverfox-agent.svg`, `icon/cleverfox-agent-1024.png` | CleverFox-Agent(에이전트의 GitHub App). 사용자가 고른 그림이라 모양을 바꾸지 않는다 |
| `icon/` | 앱 아이콘(꽉 찬 네모)과 파비콘 |

## 봇 로고

두 봇의 로고는 GitHub App 설정 화면의 Display information에 올린다. 배경색(Badge background color)은 아래와 같다.

| App | 이미지 | 배경색 |
| --- | --- | --- |
| AIND-Bot | `icon/aind-bot-1024.png` | `#0C2233` |
| CleverFox-Agent | `icon/cleverfox-agent-1024.png` | `#7A1730` |

CleverFox-Agent는 `build.py`의 `AGENT_SVG`가 원본이다. 색 가운데 `tokens.json`에 있는 것(와인 `wine-700`, 금 `gold-400` 등)만 원시값 이름으로 적고, 나머지는 원본 그대로다(aind#136).

## 이름과 물건

| 이름 | 물건 | 뜻 |
|---|---|---|
| `aind` | 쌓인 층 | 모든 프로젝트의 바탕 |
| `vault` | 이어진 점 | 이어진 지식 |
| `maat` | 저울 | 법의 균형 |
| `ptah` | 음반 | 음악 관리 |
| `dotfiles` | 터미널 | 컴퓨터 설정 |
| `translate` | 두 글자 칸 | 예비. 쓰는 프로젝트 없음 |

새 프로젝트는 `glyphs.py`에 물건 하나를 더한다. 여우는 바꾸지 않는다.

## 토큰 세 층

원시값(`--p-`) → 의미(`--s-`) → 컴포넌트(`--c-`).

- 화면 코드는 `--c-`만 읽는다. 색 번호, `--p-`, `--s-`를 직접 쓰지 않는다.
- 바탕과 글씨는 늘 같은 컴포넌트의 짝으로 쓴다. 예: `--c-button-primary-bg`와 `--c-button-primary-text`.
- 다크 모드는 의미 층만 바뀐다. 컴포넌트와 화면 코드는 그대로다.
- 다크 모드를 기본으로 강제하지 않는다. OS 설정을 따른다. `<html data-theme="light">`나 `"dark"`로 고정할 수 있다.
- shadcn/ui 화면은 템플릿의 `src/fox-theme.ts`가 OS 설정과 `data-theme`을 보고 `<html>`에 `.dark`를 붙인다. 화면의 진입 파일에서 `import "./fox-theme";`로 한 번 부른다(인증 스타터는 `AuthGate`가 부른다).

## 테마 위계

| 층 | 가진 곳 | 무엇 |
|---|---|---|
| 공통 | aind `brand/` | 간격, 버튼 모양(둥글기, 크기), 성공·오류·알림 색, 바탕과 글씨 색, 글꼴, 기본 여우(대표색의 기본값과 여우 로고) |
| 프로젝트 | 각 저장소 | 대표색(`semantic`의 `main`, `main-strong`, `on-main`, shadcn/ui 화면에서는 `--primary`, `--primary-foreground`, `--ring`. 밝은 화면·어두운 화면 둘 다)과 로고 |

- 프로젝트는 대표색과 로고만 덮어쓴다. 나머지 토큰은 고치지 않는다. 덮어쓴 대표색도 `build.py`와 같은 대비 기준을 통과해야 한다.
- 공통의 작은 변경(토큰 값만 바뀌고 이름과 층은 같음)은 템플릿 갱신으로 그대로 물려받는다.
- 공통의 큰 변경(토큰이 빠지거나 이름·뜻이 바뀜, 층 구조가 바뀜)은 aind가 그 판을 낼 때 프로젝트마다 다시 보기 이슈를 연다.
- 토큰(MIT)은 copier 템플릿으로 주고 Renovate가 퍼뜨린다. 로고는 모든 권리를 보유한 파일이라 복사하지 않고 aind `brand/logo/`의 파일을 태그를 고정한 주소로 링크한다.
- 간격 토큰은 `tokens.json`의 `space`다. 단위는 Tailwind CSS의 `--spacing` 기본값(0.25rem)과 같다. `tokens.css`에는 `--space-`로, 여우 테마에는 `--spacing`으로 간다(aind#78).

## 화면 테마(shadcn/ui)

모든 화면의 기본은 shadcn/ui다(Base UI 기반 Luma 스타일, aind#157). 사용자가 ptah의 시안 「Ptah 앱 시안」과 그 화면 ADR(ptah ADR-0012)을 승인했고(2026-12-28), 이 값을 모든 화면의 기본으로 넓히라고 지시했다(사용자 지시 2026-12-28, aind#157).

- 템플릿 node 층이 `src/fox-theme.css`를 준다. 이 파일은 `tokens.json`의 `theme`, `font`, `radius`로 `build.py`가 만든다.
- 저장소의 `src/index.css`는 이 파일을 불러오고 대표색(`--primary`, `--primary-foreground`, `--ring`)만 덮어쓴다.
- 깔기는 `just ui-init`(공식 CLI `shadcn@4.24.1 init --base base --preset luma`)다.
- 글자 대비는 템플릿의 `scripts/theme_contrast.py`가 커밋 때 잰다. 대상은 29쌍이고, 밝은 테마와 어두운 테마 모두 4.5:1 이상이어야 한다.
- 토큰 이름은 shadcn 변수(`--background`, `--primary` 등)다. `--c-` 세 층 토큰(`tokens.css`)은 shadcn을 쓰지 않는 화면과 로고 생성에 남는다.

| 항목 | 시안 값(사용자 승인) | 전(brand 2판) |
| --- | --- | --- |
| 글꼴 | Pretendard(가변 woff2를 앱에 넣음, CDN 없음), 대체 Apple SD Gothic Neo, Malgun Gothic | IBM Plex Sans KR(파일 없음) |
| 글씨 크기 | 본문 14px(`text-sm`), 작은 글씨 12~13px | 본문 17px, 최소 15px |
| 둥글기 | `--radius: .625rem`. Luma 부품은 카드와 버튼 2.6배, 입력 칸 2.2배 | 카드 28px, 버튼 18px, 입력 칸 16px |
| 밝은 테마 색(oklch) | background 1 0 0, foreground .21 .012 240, primary .5 .1 237, muted .965 .004 240, muted-foreground .5 .015 240, destructive .55 .2 27, warn .53 .15 45, success .5 .12 150(시안에 없어 더함), border .92 .005 240, sidebar .975 .004 240 | `semantic` 색 |
| 어두운 테마 색(oklch) | background .2 .01 245, foreground .96 .004 240, card .24 .012 245, primary .75 .1 232, muted .28 .012 245, muted-foreground .72 .015 240, destructive .7 .18 25, warn .8 .12 60, success .78 .14 152(시안에 없어 더함), sidebar .165 .01 245 | `semantic` 색 |

나머지 값(card, primary-foreground, input, ring, sidebar-accent, 어두운 테마의 border)은 시안을 옮긴 ptah `frontend/src/index.css`의 값이다. 전부 `tokens.json`의 `theme`에 있다.

## 규칙

1. 주황 `accent`는 그림에만 쓴다. 밝은 화면에서 글씨로 쓰기에는 대비가 낮다.
2. 한 화면에 주 버튼은 하나다.
3. 성공, 오류, 확인은 색과 함께 기호(✓ ✕ !)와 글을 적는다.
4. 로고를 늘이거나 기울이거나 다른 색으로 칠하지 않는다.
5. 카카오와 구글 버튼은 각 회사의 공식 모양을 쓰고 이 토큰을 읽지 않는다.
6. 글씨는 본문 14px, 작은 글씨 12~13px보다 작게 쓰지 않는다. 밝은 화면과 어두운 화면 모두 글자 대비 4.5:1 이상이다(전에는 15px 하한이었다. 위 「화면 테마」).

## 다시 만들기

```bash
cd brand && uv run --with cairosvg --with pillow build.py
```

대비가 기준에 못 미치면 파일을 만들지 않고 실패한다. aind의 `tests/test_brand.py`는 cairo 없이 `tokens.css`와 SVG를 다시 만들어 커밋된 파일과 같은지, 대비가 전부 통과하는지 본다(PNG·ICO는 내용을 비교하지 않는다). 맥에서 cairo 오류가 나면 `brew install cairo`를 먼저 실행한다.

## 확인하지 않은 것

- 비슷한 상표가 있는지 찾아보지 않았다.
- 사람들에게 보여 주고 시험하지 않았다.
