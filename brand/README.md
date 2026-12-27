# 여우 브랜드 2판

모든 개인 프로젝트가 같이 쓰는 로고와 테마다. 색은 `tokens.json` 한 곳에서만 고친다.

© 2026 CleverAIFox

로고와 캐릭터(`logo/`, `icon/`, `glyphs.py`, `build.py`)는 MIT에서 제외하고 모든 권리를 보유한다. `tokens.json`과 `tokens.css`는 MIT다. 자세한 내용은 [LICENSE](LICENSE).

## 파일

| 파일 | 용도 |
|---|---|
| `tokens.json` | 색, 글꼴, 크기, 둥글기의 원본 |
| `tokens.css` | 웹에서 불러 쓰는 CSS 변수. 자동 생성 |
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

## 테마 위계

| 층 | 가진 곳 | 무엇 |
|---|---|---|
| 공통 | aind `brand/` | 간격, 버튼 모양(둥글기, 크기), 성공·오류·알림 색, 바탕과 글씨 색, 글꼴, 기본 여우(대표색의 기본값과 여우 로고) |
| 프로젝트 | 각 저장소 | 대표색(`semantic`의 `main`, `main-strong`, `on-main`, 밝은 화면·어두운 화면 둘 다)과 로고 |

- 프로젝트는 대표색과 로고만 덮어쓴다. 나머지 토큰은 고치지 않는다. 덮어쓴 대표색도 `build.py`와 같은 대비 기준을 통과해야 한다.
- 공통의 작은 변경(토큰 값만 바뀌고 이름과 층은 같음)은 템플릿 갱신으로 그대로 물려받는다.
- 공통의 큰 변경(토큰이 빠지거나 이름·뜻이 바뀜, 층 구조가 바뀜)은 aind가 그 판을 낼 때 프로젝트마다 다시 보기 이슈를 연다.
- 토큰(MIT)은 copier 템플릿으로 주고 Renovate가 퍼뜨린다. 로고는 모든 권리를 보유한 파일이라 복사하지 않고 aind `brand/logo/`의 파일을 태그를 고정한 주소로 링크한다.
- 간격 토큰은 아직 `tokens.json`에 없다. 인증 스타터(CleverAIFox/aind#78)가 토큰을 처음 받아 쓸 때 더한다.

## 규칙

1. 주황 `accent`는 그림에만 쓴다. 밝은 화면에서 글씨로 쓰기에는 대비가 낮다.
2. 한 화면에 주 버튼은 하나다.
3. 성공, 오류, 확인은 색과 함께 기호(✓ ✕ !)와 글을 적는다.
4. 로고를 늘이거나 기울이거나 다른 색으로 칠하지 않는다.
5. 카카오와 구글 버튼은 각 회사의 공식 모양을 쓰고 이 토큰을 읽지 않는다.
6. 어두운 화면에서 15px보다 작은 글씨를 쓰지 않는다. 크기 토큰은 모두 15px 이상이다.

## 다시 만들기

```bash
cd brand && uv run --with cairosvg --with pillow build.py
```

대비가 기준에 못 미치면 파일을 만들지 않고 실패한다. aind의 `tests/test_brand.py`는 cairo 없이 `tokens.css`와 SVG를 다시 만들어 커밋된 파일과 같은지, 대비가 전부 통과하는지 본다(PNG·ICO는 내용을 비교하지 않는다). 맥에서 cairo 오류가 나면 `brew install cairo`를 먼저 실행한다.

## 확인하지 않은 것

- IBM Plex Sans KR 글꼴 파일은 들어 있지 않다. 없으면 기기 기본 글꼴로 보인다.
- 비슷한 상표가 있는지 찾아보지 않았다.
- 사람들에게 보여 주고 시험하지 않았다.
