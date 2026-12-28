"""``scripts/rulesets.py``(승인 구역 룰셋 켜기·끄기·확인) 시험. gh는 가짜다."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/rulesets.py"
AIND_BOT = 6312177

FAKE_GH = r"""#!/usr/bin/env python3
import json, os, re, sys
path = os.environ["GH_STATE"]
state = json.load(open(path))
args = sys.argv[2:]  # "api" 뒤
method = "GET"
if args and args[0] == "-X":
    method, args = args[1], args[2:]
url = args[0]
body = json.load(sys.stdin) if "--input" in args else None
state.setdefault("log", []).append([method, url])
m = re.fullmatch(r"repos/([^/]+/[^/]+)/rulesets(?:/(\d+))?", url)
sets = state["rulesets"].setdefault(m.group(1), [])
if m.group(2) is None and method == "GET":
    print(json.dumps([{"id": r["id"], "name": r["name"]} for r in sets]))
elif m.group(2) is None and method == "POST":
    r = dict(body, id=1000 + len(sets), current_user_can_bypass="never")
    sets.append(r)
    print(json.dumps(r))
else:
    r = next(r for r in sets if r["id"] == int(m.group(2)))
    if method == "PUT":
        r.update(body)
    print(json.dumps(r))
json.dump(state, open(path, "w"))
"""

MAIN = {
    "id": 1,
    "name": "main",
    "enforcement": "active",
    "bypass_actors": [],
    "current_user_can_bypass": "never",
    "conditions": {},
    "rules": [],
}


@pytest.fixture
def env(tmp_path):
    """가짜 gh를 PATH 맨 앞에 두고, 상태 파일 경로를 돌려준다."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "gh"
    fake.write_text(FAKE_GH)
    fake.chmod(0o755)
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"rulesets": {"CleverAIFox/dotfiles": [dict(MAIN)]}}))
    e = dict(
        os.environ,
        PATH=f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        GH_STATE=str(state),
    )
    return e, state


def run(env, *args):
    """스크립트를 돌린다."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], env=env, capture_output=True, text=True
    )


def load(state):
    """가짜 GitHub의 상태."""
    return json.loads(state.read_text())


def test_ruleset_files_match_adr_0017():
    """두 룰셋의 우회는 AIND-Bot 하나뿐이고, review만 PR 방식이다(ADR-0017)."""
    review = json.loads((ROOT / ".github/rulesets/review.json").read_text())
    branches = json.loads(
        (ROOT / ".github/rulesets/renovate-branches.json").read_text()
    )
    assert review["bypass_actors"] == [
        {
            "actor_id": AIND_BOT,
            "actor_type": "Integration",
            "bypass_mode": "pull_request",
        }
    ]
    assert branches["bypass_actors"] == [
        {"actor_id": AIND_BOT, "actor_type": "Integration", "bypass_mode": "always"}
    ]
    pr = review["rules"][0]["parameters"]
    assert pr["require_code_owner_review"] is True
    assert branches["conditions"]["ref_name"]["include"] == ["refs/heads/renovate/**"]
    assert {r["type"] for r in branches["rules"]} == {"update", "non_fast_forward"}


def test_apply_creates_then_checks_and_leaves_main(env):
    """apply는 룰셋을 만들고 확인을 통과한다. main 룰셋은 바꾸지 않는다."""
    e, state = env
    p = run(e, "apply", "dotfiles", "renovate-branches")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "확인: 켜짐" in p.stdout
    s = load(state)
    names = [r["name"] for r in s["rulesets"]["CleverAIFox/dotfiles"]]
    assert names == ["main", "renovate-branches"]
    assert not [m for m in s["log"] if m[0] != "GET" and m[1].endswith("/rulesets/1")]


def test_apply_twice_updates_instead_of_duplicating(env):
    """두 번 돌려도 룰셋은 하나다."""
    e, state = env
    run(e, "apply", "dotfiles", "review")
    p = run(e, "apply", "dotfiles", "review")
    assert p.returncode == 0, p.stdout + p.stderr
    names = [r["name"] for r in load(state)["rulesets"]["CleverAIFox/dotfiles"]]
    assert names.count("review") == 1


def test_off_and_on_keep_the_ruleset(env):
    """off는 지우지 않고 끄고, on은 다시 켠다. 꺼진 동안 check는 실패한다."""
    e, state = env
    run(e, "apply", "dotfiles", "review")
    assert run(e, "off", "dotfiles", "review").returncode == 0
    p = run(e, "check", "dotfiles", "review")
    assert p.returncode == 1 and "켜져 있지 않음" in p.stdout
    assert run(e, "on", "dotfiles", "review").returncode == 0
    assert run(e, "check", "dotfiles", "review").returncode == 0


def test_check_fails_when_bypass_was_widened(env):
    """우회 주체가 더 붙으면 check가 실패한다."""
    e, state = env
    run(e, "apply", "dotfiles", "review")
    s = load(state)
    s["rulesets"]["CleverAIFox/dotfiles"][1]["bypass_actors"].append(
        {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}
    )
    state.write_text(json.dumps(s))
    p = run(e, "check", "dotfiles", "review")
    assert p.returncode == 1 and "우회 주체가 다름" in p.stdout


def test_check_fails_when_main_ruleset_got_bypass(env):
    """main 룰셋에 우회가 생기면 check가 실패한다."""
    e, state = env
    run(e, "apply", "dotfiles", "renovate-branches")
    s = load(state)
    s["rulesets"]["CleverAIFox/dotfiles"][0]["bypass_actors"] = [{"actor_id": 1}]
    state.write_text(json.dumps(s))
    p = run(e, "check", "dotfiles", "renovate-branches")
    assert p.returncode == 1 and "main 룰셋에 우회 주체" in p.stdout
