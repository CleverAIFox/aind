"""승인 구역 룰셋(``review``, ``renovate-branches``)을 저장소 하나에 켜고 끄고 확인한다.

ADR-0017과 #112의 적용 순서 3~4단계에서 사용자가 자기 터미널에서 돌린다. 룰셋을 바꾸려면
Administration 권한이 필요해 사용자 토큰으로만 된다(CleverFox-Agent에는 없다).
룰셋 내용은 ``.github/rulesets/<이름>.json``에 있다. ``main`` 룰셋은 건드리지 않는다.

예:
    python3 scripts/rulesets.py show dotfiles
    python3 scripts/rulesets.py apply dotfiles renovate-branches
    python3 scripts/rulesets.py off dotfiles review
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RULESETS = ROOT / ".github/rulesets"
NAMES = ("renovate-branches", "review")
OWNER = "CleverAIFox"


class Failed(Exception):
    """gh가 실패했거나 확인이 맞지 않았다. 메시지가 이유다."""


def gh(*args: str, body: dict | None = None) -> Any:
    """``gh api``를 부르고 JSON 답을 돌려준다. 답이 비면 None이다."""
    cmd = ["gh", "api", *args]
    if body is not None:
        cmd += ["--input", "-"]
    p = subprocess.run(
        cmd,
        input=json.dumps(body) if body is not None else None,
        capture_output=True,
        text=True,
    )
    if p.returncode != 0:
        raise Failed(f"gh api {' '.join(args)}: {p.stderr.strip() or p.stdout.strip()}")
    return json.loads(p.stdout) if p.stdout.strip() else None


def full_name(repo: str) -> str:
    """``dotfiles``처럼 이름만 주면 주인을 붙인다."""
    return repo if "/" in repo else f"{OWNER}/{repo}"


def wanted(name: str) -> dict:
    """저장소에 있어야 할 룰셋(파일 내용)."""
    return json.loads((RULESETS / f"{name}.json").read_text("utf-8"))


def find(repo: str, name: str) -> int | None:
    """이름으로 룰셋 id를 찾는다. 없으면 None."""
    for r in gh(f"repos/{repo}/rulesets") or []:
        if r["name"] == name:
            return r["id"]
    return None


def problems(actual: dict, want: dict) -> list[str]:
    """실제 룰셋이 파일과 다른 점. 비면 맞다."""
    out = []
    if actual.get("enforcement") != "active":
        out.append(f"켜져 있지 않음({actual.get('enforcement')})")
    by = sorted(
        (b["actor_id"], b["actor_type"], b["bypass_mode"])
        for b in actual.get("bypass_actors") or []
    )
    want_by = sorted(
        (b["actor_id"], b["actor_type"], b["bypass_mode"])
        for b in want["bypass_actors"]
    )
    if by != want_by:
        out.append(f"우회 주체가 다름(지금 {by}, 맞는 값 {want_by})")
    if actual.get("current_user_can_bypass") not in ("never", None):
        out.append(f"지금 사용자도 우회할 수 있음({actual['current_user_can_bypass']})")
    if actual.get("conditions") != want["conditions"]:
        out.append("대상 브랜치가 다름")
    types = sorted(r["type"] for r in actual.get("rules") or [])
    if types != sorted(r["type"] for r in want["rules"]):
        out.append(f"규칙이 다름({types})")
    return out


def check_main(repo: str) -> list[str]:
    """``main`` 룰셋이 그대로인지(켜져 있고 우회 0) 본다."""
    rid = find(repo, "main")
    if rid is None:
        return ["main 룰셋이 없음"]
    m = gh(f"repos/{repo}/rulesets/{rid}")
    out = []
    if m.get("enforcement") != "active":
        out.append("main 룰셋이 켜져 있지 않음")
    if m.get("bypass_actors"):
        out.append("main 룰셋에 우회 주체가 있음")
    return out


def show(repo: str) -> None:
    """룰셋마다 이름, 켜짐, 우회 주체를 한 줄씩 보인다."""
    for r in gh(f"repos/{repo}/rulesets") or []:
        d = gh(f"repos/{repo}/rulesets/{r['id']}")
        by = (
            ", ".join(
                f"{b['actor_id']}({b['bypass_mode']})"
                for b in d.get("bypass_actors") or []
            )
            or "없음"
        )
        print(f"{d['name']}\t{d['enforcement']}\t우회: {by}\tid {d['id']}")


def check(repo: str, name: str) -> int:
    """룰셋이 파일과 같고 ``main`` 룰셋이 그대로면 0."""
    rid = find(repo, name)
    if rid is None:
        print(f"{repo}: {name} 룰셋이 없다.")
        return 1
    bad = problems(gh(f"repos/{repo}/rulesets/{rid}"), wanted(name)) + check_main(repo)
    if bad:
        print(f"{repo} {name} 확인 실패: " + "; ".join(bad))
        return 1
    print(f"{repo} {name} 확인: 켜짐, 우회는 AIND-Bot 하나, main 룰셋 그대로")
    return 0


def apply(repo: str, name: str) -> int:
    """파일 내용으로 룰셋을 만들거나 갱신한 뒤 확인한다."""
    rid = find(repo, name)
    if rid is None:
        gh("-X", "POST", f"repos/{repo}/rulesets", body=wanted(name))
        print(f"{repo}: {name} 룰셋을 만들었다.")
    else:
        gh("-X", "PUT", f"repos/{repo}/rulesets/{rid}", body=wanted(name))
        print(f"{repo}: {name} 룰셋을 갱신했다.")
    return check(repo, name)


def switch(repo: str, name: str, on: bool) -> int:
    """룰셋을 지우지 않고 켜거나 끈다. 설정은 남는다."""
    rid = find(repo, name)
    if rid is None:
        print(f"{repo}: {name} 룰셋이 없다. 할 일이 없다.")
        return 0 if not on else 1
    state = "active" if on else "disabled"
    gh("-X", "PUT", f"repos/{repo}/rulesets/{rid}", body={"enforcement": state})
    now = gh(f"repos/{repo}/rulesets/{rid}")["enforcement"]
    print(f"{repo}: {name} 룰셋 {now}")
    return 0 if now == state else 1


def main(argv: list[str] | None = None) -> int:
    """명령줄 입구."""
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument("action", choices=["show", "apply", "check", "off", "on"])
    p.add_argument("repo", help="저장소. 예: dotfiles 또는 주인/이름")
    p.add_argument("name", nargs="?", choices=NAMES, help="show 말고는 필수")
    a = p.parse_args(argv)
    repo = full_name(a.repo)
    if a.action != "show" and not a.name:
        p.error("룰셋 이름(renovate-branches 또는 review)을 적는다.")
    try:
        if a.action == "show":
            show(repo)
            return 0
        if a.action == "apply":
            return apply(repo, a.name)
        if a.action == "check":
            return check(repo, a.name)
        return switch(repo, a.name, a.action == "on")
    except Failed as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
