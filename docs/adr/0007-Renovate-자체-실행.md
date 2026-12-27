---
status: accepted
date: 2026-12-24
decision-makers: CleverAIFox
---

# Renovate 자체 실행: AIND-Bot 설치 토큰, Mend 앱 제거

## 맥락과 문제

aind를 릴리스하면 Renovate가 하위 저장소(vault, maat, dotfiles)에 템플릿 갱신 PR을 연다. Mend의 무료 Renovate 앱은 큐가 느려(무료는 동시 작업 1개, 정기 확인 약 4시간 주기) 릴리스 뒤 갱신 PR이 열리기까지 기다려야 했다. 템플릿 갱신은 모든 저장소 규칙의 단일 관문이라 늦게 퍼지면 저장소마다 규칙이 달라진다.

## 결정 동인

- 릴리스 직후 몇 분 안에 갱신 PR이 열린다
- 오래 사는 토큰을 만들지 않는다(#34의 "없앤다")
- Renovate가 멈추면 알 수 있다

## 고려한 선택지

- Mend 무료 앱 유지
- 개인 액세스 토큰으로 GitHub Actions에서 실행
- GitHub App(AIND-Bot) 설치 토큰으로 GitHub Actions에서 실행

## 결정

선택: "GitHub App 설치 토큰으로 직접 실행". 이유: 실행마다 1시간짜리 설치 토큰을 새로 받아 오래 사는 토큰이 없다. 실행 시점을 이벤트로 정할 수 있다.

- 실행: aind의 `.github/workflows/renovate.yml`. 대상은 AIND-Bot이 설치된 저장소 전부(aind 포함), `renovate.json`이 없는 저장소는 건너뛴다. 커밋은 GitHub API로 만들어 App 이름으로 서명된다.
- 언제: 릴리스 공개 직후, 수동(`just renovate`), aind 대시보드 체크박스(사람의 이슈 편집), 매일 07:00 KST.
- 의존성 일정(`schedule`)은 두지 않는다. 감지되면 바로 PR. 외부 의존성은 공개 3일 뒤(`minimumReleaseAge`), 우리 템플릿·액션은 바로. 주 버전이 아닌 갱신은 묶고, 필수 검사를 통과하면 자동 병합한다(#36).
- 템플릿 갱신(copier)은 빠른 길: 기다리지 않고, 묶지 않고, 자동 병합, 우선순위 10.
- 하트비트: `renovate-heartbeat.yml`이 6시간마다 마지막 성공 실행(36시간)과 워크플로 상태를 보고, 어긋나면 실패해 알린다.
- Mend 앱은 제거한다. Renovate 둘이 같은 저장소를 건드리면 서로 충돌한다.

### 결과

- 좋은 점: 릴리스 뒤 몇 분 안에 갱신 PR. 비밀은 App 비공개 키 하나(`AIND_BOT_PRIVATE_KEY`)뿐이고 실행 토큰은 1시간 뒤 만료된다.
- 나쁜 점: 실행 환경을 우리가 관리한다(액션 버전, 시간 제한 30분). 하위 저장소 대시보드 체크박스는 저장소를 넘는 트리거가 없어 바로 돌지 않는다(#62, 그동안 `just renovate`).

### 확인 방법

- 시험: 워크플로 트리거(대시보드 편집, 봇 편집 거름), 하트비트 조건, Renovate 설정(일정 없음, 3일 대기, 우리 것 예외, 자동 병합).
- 하트비트 워크플로 실패 알림.

## 추가 정보

- 이슈: CleverAIFox/aind#30, CleverAIFox/aind#36, CleverAIFox/aind#62
- 근거: CleverAIFox/vault#27 (Renovate 자체 실행·GitHub App 설치 토큰 문서)
- 근거 노트(#117): [Renovate GitHub App 실행](https://github.com/CleverAIFox/vault/blob/main/60-sources/Renovate%20GitHub%20App%20%EC%8B%A4%ED%96%89.md)

## 면접 한 문장

Renovate를 Mend 무료 앱 대신 aind의 GitHub Actions에서 1시간짜리 App 설치 토큰으로 돌려, 릴리스 직후 모든 저장소에 템플릿 갱신을 퍼뜨리고 하트비트로 멈춤을 잡는다.
