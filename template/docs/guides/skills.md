# 스킬 6단계

스킬(`.agents/skills/<이름>/SKILL.md`)은 아래 여섯 단계를 거쳐서만 들어오고 나간다(aind#115, 사용자 결정 2026-12-28). 스킬은 마지막 수단이다. 검사나 스크립트로 되면 그것으로 한다.

| 단계 | 하는 일 | 누가 | 무엇으로 |
| --- | --- | --- | --- |
| 1. 제안 | 세 번 되풀이된 일이나 사고를 찾는다 | 자동 | aind의 `just proposals`가 「[제안]」 이슈를 올린다 |
| 2. 자리 정하기 | 검사, 스크립트, 규칙으로 되는지 먼저 본다. 안 될 때만 스킬로 한다 | 자동 | 제안 이슈의 「자리 정하기」 칸 |
| 3. 승인 | 만들지 정한다 | 사용자 | 제안 이슈의 「사용자 결정」 칸 |
| 4. 시험 | 과제 3개를 스킬 없이 3번, 있이 3번 돌린다 | 자동 | `just skill-trial run <이름>` |
| 5. 합치기 | 나아졌을 때만 합친다. 아니면 까닭을 남기고 버린다 | 자동 | `trials.json`의 판정 |
| 6. 버리기 | 모델이 바뀌면 다시 시험한다. 없어도 같으면 빼자고 제안한다 | 제안은 자동, 결정은 사용자 | `just skill-trial check <이름>`, `just proposals`의 「안 쓰는 것 빼기」 |

## 시험 과제 쓰기(4단계)

`.agents/skills/<이름>/trials/tasks.json`:

```json
{
  "runner": ["claude", "-p"],
  "tasks": [
    {"id": "t1", "prompt": "에이전트에게 줄 지시", "check": ["python3", "-c", "성공이면 0으로 끝나는 검사"]}
  ]
}
```

- 과제는 3개다. 스킬이 돕는다고 주장하는 일을 실제로 시킨다.
- `check`는 사람의 판단 없이 성공과 실패를 가린다. 파일이 생겼는지, 시험이 통과하는지처럼 기계로 본다.
- 돌릴 때마다 저장소의 새 사본에서 한다. 스킬 없이 돌 때는 사본에서 그 스킬을 지운다.

## 합치기 판정(5단계)

- 합친다: 스킬을 켠 성공 수가 끈 것보다 많고, 어느 과제에서도 줄지 않았다.
- 버린다: 그 밖의 모든 경우. 까닭이 `trials.json`에 남는다.

## 근거

- 스킬 평가를 먼저 만들고, 스킬 없는 기준선과 비교하라고 한다. 과제는 셋 이상이다(Anthropic, [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices), 공식 문서).
- 다듬은 스킬은 평균 통과율을 올렸다. 그러나 작고 초점이 분명한 스킬이 큰 묶음보다 나았다([SkillsBench](https://neurips.cc/virtual/2026/poster/139353), NeurIPS 2026).
- 결과로 거르지 않고 쌓인 스킬 묶음은 나빠질 수 있다. 결과에 따라 빼는 장치가 도움이 됐다(Library Drift, ICML 2026 워크숍, 비보관 판).
- 스스로 고쳐 가는 에이전트는 안전이 나빠질 수 있다. 그래서 승인은 사람이 한다([Your Agent May Misevolve](https://proceedings.iclr.cc/paper_files/paper/2026/hash/a24cd16bc361afa78e57d31d34f3d936-Abstract-Conference.html), ICLR 2026).
