# ADR 작성 기준

## 언제 쓰나

아래 중 **하나라도** 해당하면 ADR을 쓴다. 아니면 PR 설명으로 충분하다.

1. 되돌리기 어렵다: 데이터 모델, 서비스 간 계약, 인프라 구조
2. 실제 대안을 비교하고 버렸다
3. 여러 구성 요소에 걸친다
4. 돈·보안·권한이 걸린다
5. 표준이나 기본값에서 벗어난다: 도구를 직접 만들 때, 학습 목적으로 고를 때

## 어떻게 쓰나

- 위치와 이름: `docs/adr/NNNN-제목.md` (예: `0001-백엔드-스택.md`)
- 양식: [docs/adr/0000-template.md](../adr/0000-template.md). [MADR 4.0.0](https://adr.github.io/madr/) 구조를 한국어로 옮긴 것이다.
- 상태: `proposed`, `accepted`, `rejected`, `deprecated`, `superseded by ADR-NNNN` 중 하나
- 결정을 바꿀 때는 기존 ADR을 고치지 않는다. 새 ADR을 쓰고 기존 ADR의 상태를 `superseded by`로 바꾼다.
- 맨 아래 "면접 한 문장"에 이 결정을 한 문장으로 설명한다.
