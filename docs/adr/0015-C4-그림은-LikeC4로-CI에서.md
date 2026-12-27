---
status: accepted
date: 2026-12-26
decision-makers: CleverAIFox
---

# C4 그림은 LikeC4로 쓰고 CI에서 그려 Pages에 올린다

## 결정

- C4 그림은 LikeC4 모델(`docs/c4/*.c4`)로 쓴다. 모델 하나에서 보기를 여럿 뽑는다.
- CI(`c4-pages`)가 main에서 `likec4 validate` 뒤 `likec4 build`로 정적 사이트를 만들어 GitHub Pages에 올린다. 생성물(HTML, SVG, PNG)은 커밋하지 않는다.
- PR에서는 돌지 않는다. PR에서 도는 잡은 모두 필수 검사여야 하는데, 경로 조건이 있는 잡을 필수로 두면 그림과 상관없는 PR이 막힌다. 모델 오류는 main의 실패한 실행으로 보이고 `just status`가 모은다.
- 식별자는 영문으로 쓰고, 한글은 따옴표 안의 이름, 설명, 관계, 보기 제목에 쓴다.
- LikeC4 버전은 워크플로에 고정하고 Renovate가 올린다(`# renovate:` 주석).
- 템플릿(code)은 워크플로와 원본 자리(`docs/c4/`)만 준다. 모델은 저장소가 쓴다. 모델이 없으면 워크플로는 아무것도 하지 않는다. Pages는 저장소마다 한 번 켠다.

## 이유

- 2026-12-26 aind에서 한글 모델을 실제 CI로 빌드해 Pages에 올렸고(https://cleveraifox.github.io/aind/view/index/), 브라우저 화면에서 보기 제목, 요소 이름과 설명, 관계 글자가 모두 한글로 보였다. 그림은 보는 사람의 브라우저가 그리므로 CI 기기에 한글 글꼴이 없어도 된다.
- 모델 하나에서 보기를 뽑으면 그림을 고쳐도 PR 차이가 모델 몇 줄이다.
- 생성물을 커밋하지 않으면 원본과 그림이 어긋날 일이 없다.

## 시험에서 찾은 것

- 한글 식별자(`element 사람`)는 문법 오류다.
- 문법 오류가 있어도 `likec4 build`는 빈 사이트를 만들고 0으로 끝난다. `likec4 validate`는 1로 끝난다. 그래서 `validate`를 먼저 돌린다.

## 버린 대안

CleverAIFox/aind#67의 비교 표.

- Structurizr DSL: C4 표준이지만 도구를 막 바꿔(옛 CLI 보관) CI 단계를 다시 확인해야 한다.
- C4-PlantUML, Mermaid C4: 그림마다 따로 써서 모델 하나에서 보기를 뽑지 못한다. Mermaid C4는 기능 일부가 미완성이다.
- D2: C4 전용 모델이 아니다.
- 생성물(SVG)을 커밋해 README에 바로 보이기: 원본과 그림이 어긋난다.

## 옛것은 어떻게?

4번(손댈 때). 지금 C4 그림을 가진 하위 저장소가 없다. 갱신으로 워크플로와 `docs/c4/`만 생기고, 모델은 그림이 필요해질 때 쓴다.

## 되돌리는 조건

- PNG가 필요해지면(문서에 그림 파일을 넣어야 할 때) CI 기기의 한글 글꼴을 따로 시험한다. 이번 시험은 정적 사이트만 봤다.
- LikeC4 갱신이 한 버전에 두 번 넘게 빌드를 깨면 Structurizr를 다시 본다.

## 추가 정보

- LikeC4 CLI(validate, build): https://likec4.dev/tooling/cli/ (2026-12-25 확인, #67)
- GitHub Pages 워크플로 배포: `actions/upload-pages-artifact`, `actions/deploy-pages`
- 근거 노트(#117): [LikeC4 CLI와 GitHub 배포(LikeC4)](https://github.com/CleverAIFox/vault/blob/main/60-sources/LikeC4%20CLI%EC%99%80%20GitHub%20%EB%B0%B0%ED%8F%AC%28LikeC4%29.md), [Structurizr 내보내기(Structurizr)](https://github.com/CleverAIFox/vault/blob/main/60-sources/Structurizr%20%EB%82%B4%EB%B3%B4%EB%82%B4%EA%B8%B0%28Structurizr%29.md), [C4-PlantUML 매크로 라이브러리(C4-PlantUML)](https://github.com/CleverAIFox/vault/blob/main/60-sources/C4-PlantUML%20%EB%A7%A4%ED%81%AC%EB%A1%9C%20%EB%9D%BC%EC%9D%B4%EB%B8%8C%EB%9F%AC%EB%A6%AC%28C4-PlantUML%29.md), [Mermaid C4 다이어그램(Mermaid)](https://github.com/CleverAIFox/vault/blob/main/60-sources/Mermaid%20C4%20%EB%8B%A4%EC%9D%B4%EC%96%B4%EA%B7%B8%EB%9E%A8%28Mermaid%29.md), [D2의 C4 지원(D2)](https://github.com/CleverAIFox/vault/blob/main/60-sources/D2%EC%9D%98%20C4%20%EC%A7%80%EC%9B%90%28D2%29.md)
