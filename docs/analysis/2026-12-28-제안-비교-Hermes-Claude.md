# 제안 비교: Hermes와 Claude(준비, aind#115 3번)

상태: **준비만 했다. 사용자가 고를 차례 앞에서 멈췄다**(사용자 지시 2026-12-28). Hermes는 로컬 모델(Ollama)로 돈다. 이번 작업에서는 Ollama를 쓰지 않으므로(사용자 지시) 두 제안을 아직 받지 않았다.

## 무엇을 비교하나

같은 기록 묶음을 Hermes와 Claude에게 따로 주고 제안을 3개씩 받는다. 누가 썼는지 가린 채 사용자가 더 쓸 만한 쪽을 고른다.

- Hermes가 쓸 만하면 매주 제안을 Hermes에게 맡긴다.
- 아니면 Hermes를 제안에서 뺀다.
- Hermes는 저장소를 고치지 못한다(dotfiles ADR-0003, ADR-0004의 Skill 변경 승인).

## 차례

1. **묶음 만들기:** `python3 scripts/proposals.py --bundle .tmp/compare/bundle.json`
   - 2026-12-28에 한 번 만들었다(지난 7일, 신호 3개).
   - 「칸을 비운 채 닫은 이슈가 다시 열린다」 13건
   - 「같은 곳을 또 고친다: fix(api)」 3건
   - 「안 쓰는 것 빼기」 10건
   - 묶음에는 지시문(`prompt`)과 사례 링크가 들어 있다. 두 에이전트에 같은 파일을 준다.
2. **Claude의 제안:** 새 세션에서 묶음만 주고 답을 받는다. 다른 대화 맥락은 주지 않는다. 예: `claude -p < .tmp/compare/bundle.json > .tmp/compare/claude.md`
3. **Hermes의 제안:** 사용자가 Hermes에 같은 묶음을 준다. 답을 `.tmp/compare/hermes.md`에 둔다. Hermes는 로컬 모델을 쓰므로 사용자 몫이다.
4. **가리기:** `python3 scripts/blind_compare.py make .tmp/compare/claude.md .tmp/compare/hermes.md`
   - 「가」와 「나」만 적힌 비교지(`.tmp/compare/sheet.md`)가 나온다.
   - 누가 썼는지는 열쇠 파일에만 있다.
5. **고르기(사용자):** 비교지를 읽고 `python3 scripts/blind_compare.py reveal 가`(또는 `나`)를 친다. 그때 열쇠가 열린다.
6. **적기:** 아래 「결과」에 고른 쪽, 쓴 쪽, 까닭을 적는다. 그 결과로 Hermes를 매주 제안에 쓸지 정한다(사용자 결정).

## 미리 정한 기준

- 고르는 사람은 사용자 한 명이다. 비교지만 보고 고른다.
- 비교지 하나로 정한다. 같은 묶음으로 다시 돌려 고르지 않는다.
- 둘 다 쓸 만하지 않으면 「둘 다 아님」으로 적는다. 그때 Hermes는 뺀다.

## 결과

(사용자가 고를 차례. 아직 비어 있다.)

| 날짜 | 고른 쪽 | 쓴 쪽 | 까닭 | 결정 |
| --- | --- | --- | --- | --- |
| | | | | |
