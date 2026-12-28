#!/usr/bin/env python3
"""안 쓰는 것 빼기(aind#115 4번): 안 쓴 버튼, 걸리지 않은 검사, 잰 적 없는 스킬.

목록만 만든다. 빼는 일은 사용자가 정한다(사용자 결정 2026-12-28). ``just unused``가
보여 주고, ``just proposals --post``가 한 제안 이슈로 묶어 올린다.

어디서 보나(읽기만):

- **버튼(just 레시피)**: aind와 ``repos.txt`` 저장소의 ``justfile``(GitHub main)에서
  레시피를 읽는다. 이 기기의 Claude Code 대화 기록(``~/.claude/projects/*/*.jsonl``)에서
  Bash로 친 ``just <이름>``을 쓴 것으로 센다. 사람이 터미널에서 친 것은 보이지 않는다.
- **검사(pre-commit 훅)**: 같은 대화 기록의 ``<훅 이름>....Passed/Failed`` 줄. 돈 적은
  있는데 ``Failed``가 한 번도 없는 훅이 후보다.
- Actions 워크플로는 승인 구역(``.github/``, ADR-0017)이라 빼자고 하지 않는다.
- **스킬**: ``.agents/skills/<이름>/``에 시험 기록(``trials.json``, 스킬 6단계)이
  없는 것.

걸리지 않는 것이 정상인 안전장치(비밀값, 가드, 승인 구역, 의존성 검토 등, ``SAFETY``)는
목록에 넣지 않는다. 기록이 ``DAYS``일보다 짧으면 그 길이를 함께 적는다.

    python3 scripts/unused.py [--days 60]
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repos  # noqa: E402

HOME = "CleverAIFox/aind"
DAYS = 60
SAFETY = re.compile(
    r"secret|gitleaks|private.key|guard|forbidden|large files|commit to branch|"
    r"merge conflict|dependency|codeql|code.scanning|checklist|keychain|비밀|"
    r"codeowners|zizmor|rulesets?",
    re.I,
)
# justfile의 지시어(레시피가 아니다)와 인자 없는 just가 부르는 default.
KEYWORDS = {"set", "import", "mod", "alias", "export", "default"}
RECIPE = re.compile(r"^@?([a-z][\w-]*)(?:[ \t][^:\n]*)?:(?!=)", re.M)
# 명령 자리의 just만 센다(줄 처음, &&, ||, ;, |, $( 뒤. 앞의 VAR=값은 건너뛴다).
# heredoc 본문이나 따옴표 안의 글에 적힌 just는 세지 않으려고 한다.
USED = re.compile(
    r"(?:^|&&|\|\||;|\||\$\()[ \t]*(?:[A-Z_][A-Z0-9_]*=\S*[ \t]+)*"
    r"just[ \t]+(?:--\S+[ \t]+)*([a-z][\w-]*)",
    re.M,
)
HOOK = re.compile(r"^(\S.*?)\.{3,}(Passed|Failed)\s*$", re.M)


@dataclass
class Found:
    """목록 하나."""

    items: list[str] = field(default_factory=list)
    span_days: int = 0
    notes: list[str] = field(default_factory=list)


def transcripts(root: Path | None = None) -> list[Path]:
    """이 기기의 Claude Code 대화 기록 파일."""
    base = root or Path(os.environ.get("AIND_TRANSCRIPTS", "~/.claude/projects"))
    base = base.expanduser()
    return sorted(base.glob("*/*.jsonl")) if base.is_dir() else []


def texts(entry: dict) -> tuple[list[str], list[str]]:
    """기록 한 줄의 (Bash 명령들, 도구 결과 글들)."""
    content = (entry.get("message") or {}).get("content")
    commands, results = [], []
    for c in content if isinstance(content, list) else []:
        if not isinstance(c, dict):
            continue
        if c.get("type") == "tool_use" and c.get("name") == "Bash":
            commands.append(str((c.get("input") or {}).get("command", "")))
        elif c.get("type") == "tool_result":
            body = c.get("content")
            if isinstance(body, list):
                body = " ".join(
                    str(b.get("text", "")) for b in body if isinstance(b, dict)
                )
            results.append(str(body or ""))
    return commands, results


def read_log(files: list[Path], start: datetime) -> tuple[dict, dict, datetime | None]:
    """(레시피별 마지막 쓴 때, 훅별 {Passed, Failed} 수, 가장 이른 기록)."""
    used: dict[str, datetime] = {}
    hooks: dict[str, dict[str, int]] = defaultdict(lambda: {"Passed": 0, "Failed": 0})
    first: datetime | None = None
    for f in files:
        for line in f.open(encoding="utf-8", errors="replace"):
            if "just " not in line and "...." not in line:
                continue
            try:
                entry = json.loads(line)
                at = datetime.fromisoformat(entry["timestamp"].replace("Z", "+00:00"))
            except (ValueError, KeyError, TypeError):
                continue
            if at < start:
                continue
            first = at if first is None or at < first else first
            commands, results = texts(entry)
            for cmd in commands:
                for name in USED.findall(cmd):
                    used[name] = max(used.get(name, at), at)
            for text in results:
                for name, state in HOOK.findall(text):
                    hooks[name.strip()][state] += 1
    return used, hooks, first


def recipes(repo: str) -> set[str]:
    """저장소 main의 justfile 레시피 이름."""
    try:
        data = json.loads(repos.run(["gh", "api", f"repos/{repo}/contents/justfile"]))
    except (repos.Failed, ValueError):
        return set()
    text = base64.b64decode(data.get("content", "")).decode("utf-8", "replace")
    return set(RECIPE.findall(text)) - KEYWORDS


def skills_without_trials(repo: str) -> list[str]:
    """시험 기록(trials.json)이 없는 스킬."""
    try:
        listing = json.loads(
            repos.run(["gh", "api", f"repos/{repo}/contents/.agents/skills"])
        )
    except (repos.Failed, ValueError):
        return []
    out = []
    for d in listing if isinstance(listing, list) else []:
        if d.get("type") != "dir":
            continue
        try:
            repos.run(
                [
                    "gh",
                    "api",
                    f"repos/{repo}/contents/.agents/skills/{d['name']}/trials.json",
                ]
            )
        except repos.Failed:
            out.append(d["name"])
    return out


def find(days: int = DAYS, names: list[str] | None = None) -> Found:
    """안 쓰는 것 목록."""
    start = datetime.now(UTC) - timedelta(days=days)
    names = names or [HOME, *(r.name for r in repos.load())]
    used, hooks, first = read_log(transcripts(), start)
    found = Found()
    found.span_days = (datetime.now(UTC) - first).days if first else 0
    all_recipes: dict[str, list[str]] = defaultdict(list)
    for repo in names:
        for name in recipes(repo) - KEYWORDS:
            all_recipes[name].append(repo.split("/")[1])
    for name in sorted(all_recipes):
        if name not in used and not SAFETY.search(name):
            where = ", ".join(sorted(all_recipes[name]))
            found.items.append(f"버튼 `just {name}`: 쓴 기록 없음({where})")
    for name, n in sorted(hooks.items()):
        if n["Passed"] and not n["Failed"] and not SAFETY.search(name):
            found.items.append(
                f"pre-commit `{name}`: {n['Passed']}번 돌고 한 번도 걸리지 않음"
            )
    for repo in names:
        short = repo.split("/")[1]
        for skill in skills_without_trials(repo):
            found.items.append(
                f"스킬 `{skill}`({short}): 효과를 잰 기록(trials.json) 없음"
            )
    if found.span_days < days:
        found.notes.append(
            f"대화 기록이 {found.span_days}일치뿐이다({days}일 기준). "
            "기록이 짧아 「안 썼다」가 아니라 「쓴 기록이 없다」로 읽는다."
        )
    found.notes.append(
        "사람이 터미널에서 친 just와 로컬에서만 걸린 훅 가운데 대화 기록에 없는 것은 "
        "보이지 않는다."
    )
    return found


def markdown(found: Found) -> str:
    """제안 이슈에 넣을 글."""
    lines = [f"- [ ] {x}" for x in found.items]
    notes = "\n".join(f"- {n}" for n in found.notes)
    return (
        "오래 안 쓴 버튼, 한 번도 걸리지 않은 검사, 효과를 잰 적 없는 스킬의 목록이다. "
        "칸마다 뺄지(사용자 결정) 정한다.\n\n"
        + "\n".join(lines)
        + f"\n\n읽는 법:\n{notes}\n- 안전장치(비밀값, 가드, 승인 구역, 의존성 검토)와 "
        "Actions 워크플로(승인 구역)는 넣지 않았다."
    )


def main(argv: list[str] | None = None) -> int:
    """목록을 보인다."""
    p = argparse.ArgumentParser(description="안 쓰는 것 목록")
    p.add_argument("--days", type=int, default=DAYS)
    a = p.parse_args(argv)
    try:
        found = find(a.days)
    except repos.Failed as e:
        print(f"! 기록을 읽지 못했다: {e}", file=sys.stderr)
        return 1
    print(markdown(found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
