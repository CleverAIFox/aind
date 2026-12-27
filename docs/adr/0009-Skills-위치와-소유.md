---
status: accepted
date: 2026-12-25
decision-makers: CleverAIFox
---

# Skills 위치와 소유: 정본 .agents/skills, 스킬별 링크, aind- 접두사

## 맥락과 문제

Claude Code와 Hermes Agent 모두 Agent Skills 형식(`SKILL.md`)을 쓰지만 읽는 위치가 다르다. Claude Code는 저장소의 `.claude/skills/`를 읽는다. 링크 없이 `.agents/skills/`에만 둔 스킬은 읽지 않았다(2026-12-24 실행 확인, Claude Code 2.1.352). Hermes는 신뢰 등록(`hermes skills trust`) 뒤 저장소의 `.agents/skills/`를 읽는다(원고 근거: https://hermesagent.com/docs/user-guide/features/skills). 위치를 정하지 않으면 같은 절차가 두 곳에 생기고 서로 달라진다. 템플릿이 퍼뜨리는 스킬과 프로젝트 스킬이 섞이면 갱신 때 어느 것을 덮어쓸지도 모른다.

## 결정 동인

- 한 스킬은 한 곳에(두 벌 금지)
- 여러 도구가 같은 파일을 읽는다
- 템플릿 갱신이 프로젝트 스킬을 덮지 않는다

## 고려한 선택지

- `.claude/skills/`에 정본
- `.agents/skills/`에 정본, `.claude/skills` 폴더 전체를 링크
- `.agents/skills/`에 정본, 스킬마다 링크

## 결정

선택: "`.agents/skills/`에 정본, 스킬마다 링크".

### 위치(원고 3번)

- 저장소 스킬의 정본은 `.agents/skills/<이름>/SKILL.md`다. Hermes가 저장소 스킬로 읽는 위치이고 여러 도구가 모이는 중립 위치다.
- Claude Code용으로 스킬마다 링크를 건다: `.claude/skills/<이름>` → `../../.agents/skills/<이름>`. 폴더 전체가 아니라 스킬 단위로 거는 것은 Claude 전용 스킬이 생겨도 섞어 둘 수 있게 하려는 것이다. `.claude/skills` 폴더 자체를 링크로 두는 방식은 Claude Code 문서에 없다(2026-12-24 확인). 스킬별 링크는 문서(https://code.claude.com/docs/en/skills.md, "Symlinked folders")와 실행으로 확인했다.
- 링크는 `just setup`(`scripts/skills.py --link`)이 만들고, `just check`(`--check`)가 빠진 링크, 틀린 대상, `.claude/skills`에 직접 둔 스킬을 잡는다(#21).
- 지침 파일은 AGENTS.md 하나다. `CLAUDE.md`, `CLAUDE.local.md`, `.hermes.md`, `HERMES.md`, `AGENTS.override.md`, `.cursorrules`, `.kiro/steering/`은 두지 않고 훅·CI·`just check`가 막는다. 하나라도 있으면 Hermes나 Claude Code가 AGENTS.md 대신 그것을 읽는다(#18, #49, ADR-0008).

### 소유(원고 4번)

- aind 템플릿이 퍼뜨리는 스킬은 이름을 `aind-`로 시작하고 템플릿 소유다. 템플릿 갱신 때 덮어쓴다.
- 그 밖의 스킬은 프로젝트 소유다. 프로젝트 스킬에는 `aind-`를 쓰지 않는다.

무엇을 스킬로 만들지, 언제 만들지, Hermes 초안을 어떻게 올릴지(원고 1·2·5번)는 vault에서 다룬다(CleverAIFox/vault#68).

### 결과

- 좋은 점: Claude Code와 Hermes가 같은 스킬 파일을 읽는다. 이름만 보고 템플릿 스킬과 프로젝트 스킬을 가른다.
- 나쁜 점: 스킬별 링크와 금지 파일 가드를 유지해야 한다. 링크를 지원하지 않는 환경(일부 Windows 설정 등)은 따로 다뤄야 한다(확인 필요).

### 확인 방법

- 시험: 링크가 빠지거나 틀리면 `scripts/skills.py --check`가 실패한다. 금지 지침 파일은 훅과 `just check`가 막는다.

### 다시 볼 조건

- Claude Code가 `.agents/skills`를 직접 읽게 되면 링크를 지운다.
- 스킬이 열 개를 넘어 서로 겹치기 시작하면 통합·분류 기준을 정한다.

## 추가 정보

- 이슈: CleverAIFox/aind#32, CleverAIFox/aind#21
- 원고: 「Skills 운영」(2026-12-21). 3·4번만 여기에, 1·2·5번은 CleverAIFox/vault#68
- 근거 색인: CleverAIFox/vault#37
- 근거 노트(#117): [Hermes Agent Skills](https://github.com/CleverAIFox/vault/blob/main/60-sources/Hermes%20Agent%20Skills.md), [Agent Skills 형식(agentskills.io)](https://github.com/CleverAIFox/vault/blob/main/60-sources/Agent%20Skills%20%ED%98%95%EC%8B%9D%28agentskills.io%29.md), [Skills 위치와 읽기(Claude Code)](https://github.com/CleverAIFox/vault/blob/main/60-sources/Skills%20%EC%9C%84%EC%B9%98%EC%99%80%20%EC%9D%BD%EA%B8%B0%28Claude%20Code%29.md)(#127)

## 면접 한 문장

스킬 원본은 도구 중립 위치인 `.agents/skills`에 한 벌만 두고 Claude Code에는 스킬마다 링크를 걸며, 템플릿이 퍼뜨리는 스킬만 `aind-`로 시작해 템플릿이 소유한다.
