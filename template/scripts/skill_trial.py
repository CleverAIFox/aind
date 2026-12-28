#!/usr/bin/env python3
"""스킬 6단계의 시험과 합치기 판정(aind#115 2번, ``docs/guides/skills.md``).

스킬마다 ``.agents/skills/<이름>/trials/tasks.json``에 과제 3개를 둔다. 과제마다
에이전트에게 줄 지시(``prompt``)와, 끝난 뒤 성공을 가리는 명령(``check``, 끝 코드 0이면
성공)이 있다. 시험은 과제마다 스킬 없이 3번, 스킬을 켜고 3번 돌린다.

- 돌릴 때마다 저장소의 새 사본(``.tmp/skill-trial/``의 ``git clone --local``)에서 한다.
  스킬 없이 돌 때는 사본에서 그 스킬의 원본과 링크를 지운다.
- 에이전트 명령은 ``tasks.json``의 ``runner``다. 지시는 표준 입력으로 받는다. 기본은
  ``claude -p``다. 시험에서는 가짜 명령을 쓴다.
- 결과는 ``.agents/skills/<이름>/trials.json``에 남는다: 모델(``model``), 때, 과제마다
  두 경우의 성공 수, 판정.

판정(5단계 「합치기」): 스킬을 켠 성공률이 끈 것보다 높고, 어느 과제에서도 나빠지지
않았을 때만 「합친다」. 아니면 「버린다」와 까닭이다.
6단계 「버리기」: 기록의 모델이 지금 모델과 다르면 다시 시험한다(``check``가 알린다).

    python3 scripts/skill_trial.py run <스킬> [--model 이름]
    python3 scripts/skill_trial.py check <스킬> [--model 이름]   기록이 지금 모델 것인가

표준 라이브러리만 쓴다. 저장소에서는 ``trials.json``만 쓴다.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(".agents/skills")
LINKS = Path(".claude/skills")
WORK = ROOT / ".tmp/skill-trial"
REPEAT = 3
TASKS = 3
TIMEOUT = 900


class Refused(Exception):
    """시험할 수 없다. 메시지가 까닭이다."""


def load_tasks(skill: str) -> dict:
    """과제 파일. 과제 3개와 runner가 있어야 한다."""
    path = ROOT / SOURCE / skill / "trials/tasks.json"
    if not path.exists():
        raise Refused(f"{path.relative_to(ROOT)}가 없다(과제 {TASKS}개를 먼저 쓴다)")
    spec = json.loads(path.read_text("utf-8"))
    tasks = spec.get("tasks", [])
    if len(tasks) != TASKS:
        raise Refused(f"과제는 {TASKS}개여야 한다(지금 {len(tasks)}개)")
    for t in tasks:
        missing = [k for k in ("id", "prompt", "check") if k not in t]
        if missing:
            raise Refused(f"과제 {t.get('id', '?')}에 {', '.join(missing)}가 없다")
    spec.setdefault("runner", ["claude", "-p"])
    return spec


def copy_repo(name: str) -> Path:
    """저장소의 새 사본."""
    dst = WORK / name
    if dst.exists():
        shutil.rmtree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["git", "clone", "-q", "--local", str(ROOT), str(dst)],
        check=True,
        capture_output=True,
    )
    return dst


def without_skill(repo: Path, skill: str) -> None:
    """사본에서 스킬을 뺀다."""
    shutil.rmtree(repo / SOURCE / skill, ignore_errors=True)
    link = repo / LINKS / skill
    if link.is_symlink() or link.exists():
        link.unlink()


def one(spec: dict, task: dict, skill: str, on: bool, n: int) -> bool:
    """한 번 돌리고 성공했는지."""
    repo = copy_repo(f"{skill}-{task['id']}-{'on' if on else 'off'}-{n}")
    if not on:
        without_skill(repo, skill)
    try:
        subprocess.run(
            spec["runner"],
            input=task["prompt"],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return False
    done = subprocess.run(task["check"], cwd=repo, capture_output=True, check=False)
    shutil.rmtree(repo, ignore_errors=True)
    return done.returncode == 0


def verdict(results: dict) -> tuple[str, str]:
    """(합친다|버린다, 까닭)."""
    on = sum(r["on"] for r in results.values())
    off = sum(r["off"] for r in results.values())
    worse = [k for k, r in results.items() if r["on"] < r["off"]]
    if worse:
        return "버린다", f"과제 {', '.join(worse)}에서 스킬을 켜니 나빠졌다"
    if on <= off:
        return "버린다", f"스킬 없이 {off}번, 있이 {on}번 성공해 나아지지 않았다"
    return "합친다", f"스킬 없이 {off}번, 있이 {on}번 성공했다(과제마다 {REPEAT}번씩)"


def run(skill: str, model: str) -> int:
    """시험하고 trials.json에 남긴다. 합친다면 0, 버린다면 1."""
    spec = load_tasks(skill)
    results = {}
    for task in spec["tasks"]:
        r = {"off": 0, "on": 0}
        for on in (False, True):
            for n in range(REPEAT):
                r["on" if on else "off"] += one(spec, task, skill, on, n)
        results[task["id"]] = r
        print(f"{task['id']}: 스킬 없이 {r['off']}/{REPEAT}, 있이 {r['on']}/{REPEAT}")
    decision, why = verdict(results)
    record = {
        "skill": skill,
        "model": model,
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "repeat": REPEAT,
        "results": results,
        "decision": decision,
        "why": why,
    }
    out = ROOT / SOURCE / skill / "trials.json"
    out.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(f"판정: {decision}. {why}\n기록: {out.relative_to(ROOT)}")
    return 0 if decision == "합친다" else 1


def check(skill: str, model: str) -> int:
    """기록이 있고 지금 모델의 것인가. 아니면 다시 시험하라고 알린다(6단계)."""
    path = ROOT / SOURCE / skill / "trials.json"
    if not path.exists():
        print(f"{skill}: 시험 기록이 없다. just skill-trial run {skill}")
        return 1
    rec = json.loads(path.read_text("utf-8"))
    if rec.get("model") != model:
        print(
            f"{skill}: 기록은 {rec.get('model')}의 것이다. 모델이 바뀌어 다시 시험한다."
        )
        return 1
    print(f"{skill}: {rec['decision']}({rec['why']}, {rec['at']})")
    return 0


def main(argv: list[str] | None = None) -> int:
    """명령줄 입구."""
    p = argparse.ArgumentParser(description="스킬 6단계 시험")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("run", "check"):
        s = sub.add_parser(name)
        s.add_argument("skill")
        s.add_argument("--model", default="claude-opus-5-5")
    a = p.parse_args(argv)
    try:
        return run(a.skill, a.model) if a.cmd == "run" else check(a.skill, a.model)
    except Refused as e:
        print(f"시험 멈춤: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
