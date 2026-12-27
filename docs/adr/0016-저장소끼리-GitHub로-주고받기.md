---
status: accepted
date: 2026-12-27
decision-makers: CleverAIFox
---

# 저장소끼리 일은 GitHub 이슈와 초안 PR로만 주고받는다

## 맥락과 문제

저장소마다 에이전트 세션이 따로 돈다. 한 세션이 다른 저장소의 일을 발견했을 때 세션끼리 직접 인계하면 기록이 대화에만 남고, 받는 세션이 언제 무엇부터 할지 알 수 없다. 저장소가 공개라 누구나 이슈와 댓글을 쓸 수 있으므로, 이슈를 할 일로 읽는 방식은 남이 쓴 글을 지시로 따를 위험도 함께 진다.

## 결정 동인

- 주고받은 일이 GitHub에 남아 사람이 언제든 볼 수 있다.
- 받는 세션이 시작할 때 무엇부터 할지 한 명령으로 안다.
- 남이 쓴 이슈, 댓글, PR이 에이전트의 지시가 되지 않는다.

## 고려한 선택지

- GitHub 이슈와 초안 PR만 쓰고, 받는 쪽은 `just inbox`로 본다
- 세션끼리 직접 메시지로 인계한다
- 보내는 세션이 받는 저장소의 파일을 직접 고친다

## 결정

선택: "GitHub 이슈와 초안 PR만 쓰고, 받는 쪽은 `just inbox`로 본다". 이유: 세 동인을 모두 만족하는 유일한 선택지다. 규칙은 `AGENTS.md`의 "저장소끼리 주고받기"에 둔다.

- 부탁은 받는 저장소의 이슈로 한다. 코드까지 넘길 때는 받는 저장소에 초안 PR을 올리고, 합치는 일은 받는 저장소의 세션만 한다. 다른 저장소의 파일은 직접 고치지 않는다.
- 이슈 양식(task, feature)에 "보낸 곳" 칸을 둔다.
- `just inbox`(`scripts/inbox.py`)는 저장소 주인이 쓴 열린 이슈를 라벨 "급함" 먼저, 그다음 오래된 것 순서로 보여 준다. 본문의 선행(`선행: #번호`, 양식의 "선행" 칸)이 열려 있으면 뒤로 보낸다. 주인의 초안 PR, 받지 않은 aind 판, 라벨 "사람"이 붙은 이슈(따로 묶음)도 보여 준다. Renovate의 Dependency Dashboard는 뺀다.
- 주인이 아닌 사람이 쓴 이슈, 초안 PR, 댓글은 제목과 개수만 「확인 필요」로 보여 주고 본문은 출력하지 않는다.
- GitHub를 읽지 못하면 "없음"으로 보이지 않게 오류를 내고 1로 끝난다.
- "급함" 라벨은 `scripts/github-settings.sh`가 만든다. 그전의 "급한 것 먼저" 규칙에는 급한 것을 가리는 표시가 없었다.
- "급함"은 아래 셋 가운데 하나일 때만 붙인다. 등급은 늘리지 않는다(#113). 보내는 쪽이 붙이고 어느 것인지 이슈에 한 줄 적는다. 이슈 양식의 "급함 기준" 칸이 그 한 줄이다. 기준에 맞지 않으면 받는 쪽이 까닭을 적고 뗄 수 있다.
  1. main이나 자동 검사가 깨졌다.
  2. 비밀값이 샜거나 데이터를 잃을 수 있다.
  3. 다른 저장소가 이것 때문에 멈췄고, 돌아갈 방법이 없다.

옛것은 어떻게?: 4번(손댈 때 고친다). 이미 있는 이슈에 "보낸 곳"을 소급해 채우지 않는다. 라벨 "급함"은 템플릿 갱신 뒤 `scripts/github-settings.sh`를 다시 돌리면 생긴다.

### 결과

- 좋은 점: 주고받은 일과 순서가 GitHub에 남고, 받는 세션은 `just inbox` 하나로 시작한다.
- 좋은 점: 남이 쓴 글의 본문이 에이전트의 입력에 들어가지 않는다.
- 나쁜 점: 답을 이슈로 기다려야 하므로 직접 인계보다 느리다.
- 나쁜 점: 주인만 할 일로 읽으므로, 협업자가 생기면 규칙을 다시 정해야 한다.

### 확인 방법

`tests/test_inbox.py`: 주인이 아닌 사람의 이슈와 댓글이 할 일에 나오지 않는다. 라벨 "사람" 이슈가 할 일에 섞이지 않는다. 선행이 열린 이슈가 뒤로 간다. GitHub에 닿지 않으면 오류로 끝난다.

## 추가 정보

- 이슈: CleverAIFox/aind#108(설계 대화, 사용자 승인 2026-12-27)
- 자료 노트 이슈: CleverAIFox/vault#152(여러 세션 협업 자료 노트)
- 급함 기준: CleverAIFox/aind#113
- 사용자 승인: 2026-12-27(#113)
- 근거 노트(#117): [MetaGPT 다중 에이전트 협업(Hong)](https://github.com/CleverAIFox/vault/blob/main/60-sources/MetaGPT%20%EB%8B%A4%EC%A4%91%20%EC%97%90%EC%9D%B4%EC%A0%84%ED%8A%B8%20%ED%98%91%EC%97%85%28Hong%29.md), [다중 에이전트 상태 관리(STORM)](https://github.com/CleverAIFox/vault/blob/main/60-sources/%EB%8B%A4%EC%A4%91%20%EC%97%90%EC%9D%B4%EC%A0%84%ED%8A%B8%20%EC%83%81%ED%83%9C%20%EA%B4%80%EB%A6%AC%28STORM%29.md), [비동기 소프트웨어 공학 에이전트 전략(Geng·Neubig)](https://github.com/CleverAIFox/vault/blob/main/60-sources/%EB%B9%84%EB%8F%99%EA%B8%B0%20%EC%86%8C%ED%94%84%ED%8A%B8%EC%9B%A8%EC%96%B4%20%EA%B3%B5%ED%95%99%20%EC%97%90%EC%9D%B4%EC%A0%84%ED%8A%B8%20%EC%A0%84%EB%9E%B5%28Geng%C2%B7Neubig%29.md), [InnerSource 기여자 학습 과정(InnerSource Commons)](https://github.com/CleverAIFox/vault/blob/main/60-sources/InnerSource%20%EA%B8%B0%EC%97%AC%EC%9E%90%20%ED%95%99%EC%8A%B5%20%EA%B3%BC%EC%A0%95%28InnerSource%20Commons%29.md). 급함 기준의 자료(Google Issue Tracker, Kubernetes, Herraiz 2008)는 노트 작성 전(CleverAIFox/vault#164)

## 면접 한 문장

저장소마다 따로 도는 에이전트가 일을 GitHub 이슈와 초안 PR로만 주고받게 하고, 저장소 주인이 쓴 것만 할 일로 읽게 해 기록과 안전을 함께 얻었다.
