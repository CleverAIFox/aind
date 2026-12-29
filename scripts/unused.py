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
목록에 넣지 않는다.

틀린 제안을 막는 규칙(사용자 결정 2026-12-29, aind#177):

- 스크립트(``scripts/``)나 다른 레시피가 부르는 버튼은 쓴 것으로 센다. ``just <이름>``을
  부르거나, 그 버튼이 돌리는 스크립트를 직접 부르는 것(예: ``release.sh``가
  ``release_check.py``를 부름) 모두다.
- 생긴 지 ``DAYS``일이 안 된 버튼(justfile의 그 줄, GitHub blame)과 스킬(첫 커밋),
  처음 돈 지 ``DAYS``일이 안 된 훅은 제안하지 않는다.
- 대화 기록이 ``DAYS``일보다 짧으면 버튼과 훅은 제안하지 않는다. 「안 썼다」를 말할
  기록이 모자라다.
- 드물게 쓰는 것이 정상인 버튼은 ``unused_keep.txt``에 까닭과 함께 둔다.

    python3 scripts/unused.py [--days 60]
"""

from __future__ import annotations

import argparse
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
# 스크립트나 레시피 본문 어디서든 부르는 just(명령 자리만이 아니다. 글로 쓴 이름도
# 쓴 것으로 쳐서 덜 제안하는 쪽으로 틀린다).
CALLS = re.compile(r"\bjust[ \t]+(?:--\S+[ \t]+)*([a-z][\w-]*)")
SCRIPT = re.compile(r"\bscripts/([\w.-]+\.(?:py|sh))\b")
KEEP = Path(__file__).resolve().parent / "unused_keep.txt"
QUERY = """query($owner:String!,$name:String!){repository(owner:$owner,name:$name){
j:object(expression:"HEAD:justfile"){... on Blob{text}}
s:object(expression:"HEAD:scripts"){... on Tree{entries{name
object{... on Blob{text}}}}}
c:object(expression:"HEAD"){... on Commit{blame(path:"justfile"){ranges{
startingLine endingLine commit{committedDate}}}}}}}"""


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
    """(레시피별 마지막 쓴 때, 훅별 {Passed, Failed, first} , 가장 이른 기록).

    ``first``는 그 훅이 기록에 처음 나온 때(POSIX 초)다.
    """
    used: dict[str, datetime] = {}
    hooks: dict[str, dict[str, float]] = defaultdict(
        lambda: {"Passed": 0, "Failed": 0, "first": float("inf")}
    )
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
            # 기록의 길이와 훅이 처음 돈 때는 창 밖의 기록까지 본다.
            first = at if first is None or at < first else first
            commands, results = texts(entry)
            for text in results:
                for name, state in HOOK.findall(text):
                    h = hooks[name.strip()]
                    h["first"] = min(h["first"], at.timestamp())
                    if at >= start:
                        h[state] += 1
            if at < start:
                continue
            for cmd in commands:
                for name in USED.findall(cmd):
                    used[name] = max(used.get(name, at), at)
    return used, hooks, first


@dataclass
class Recipe:
    """justfile의 레시피 하나."""

    name: str
    line: int
    deps: list[str]
    body: str


@dataclass
class Source:
    """저장소 하나에서 읽은 것: justfile, 줄마다 마지막으로 바뀐 때, 스크립트."""

    justfile: str = ""
    born: dict[int, datetime] = field(default_factory=dict)
    scripts: dict[str, str] = field(default_factory=dict)


def fetch(repo: str) -> Source:
    """GitHub에서 justfile, blame, ``scripts/``의 글을 한 번에 읽는다."""
    owner, name = repo.split("/")
    try:
        out = repos.run(
            ["gh", "api", "graphql", "-f", f"owner={owner}", "-f", f"name={name}"]
            + ["-f", f"query={QUERY}"]
        )
        data = json.loads(out)["data"]["repository"]
    except (repos.Failed, ValueError, KeyError, TypeError):
        return Source()
    src = Source(justfile=((data.get("j") or {}).get("text") or ""))
    blame = ((data.get("c") or {}).get("blame") or {}).get("ranges") or []
    for r in blame:
        at = datetime.fromisoformat(r["commit"]["committedDate"].replace("Z", "+00:00"))
        for n in range(r["startingLine"], r["endingLine"] + 1):
            src.born[n] = at
    for e in (data.get("s") or {}).get("entries") or []:
        text = (e.get("object") or {}).get("text")
        if text:
            src.scripts[e["name"]] = text
    return src


def parse(text: str) -> list[Recipe]:
    """justfile의 레시피(이름, 머리 줄 번호, 앞선 레시피, 본문)."""
    out: list[Recipe] = []
    lines = text.splitlines()
    for n, line in enumerate(lines, 1):
        m = RECIPE.match(line)
        if not m or m[1] in KEYWORDS:
            continue
        head = line.split(":", 1)[1] if ":" in line else ""
        deps = re.findall(r"[a-z][\w-]*", head.split("#", 1)[0])
        body = []
        for nxt in lines[n:]:
            if nxt and not nxt[0].isspace():
                break
            body.append(nxt)
        out.append(Recipe(m[1], n, deps, "\n".join(body)))
    return out


def recipes(repo: str) -> set[str]:
    """저장소 main의 justfile 레시피 이름."""
    return {r.name for r in parse(fetch(repo).justfile)}


def called(sources: list[Source]) -> set[str]:
    """스크립트나 다른 레시피가 부르는 버튼."""
    out: set[str] = set()
    for src in sources:
        rs = parse(src.justfile)
        texts = list(src.scripts.values())
        for r in rs:
            out.update(CALLS.findall(r.body))
            out.update(r.deps)
        for t in texts:
            out.update(CALLS.findall(t))
        for r in rs:
            mine = set(SCRIPT.findall(r.body))
            others = texts + [o.body for o in rs if o.name != r.name]
            if any(re.search(rf"\b{re.escape(f)}\b", o) for f in mine for o in others):
                out.add(r.name)
    return out


def keep() -> dict[str, str]:
    """드물게 쓰는 것이 정상인 버튼과 그 까닭(``unused_keep.txt``)."""
    out: dict[str, str] = {}
    if KEEP.exists():
        for line in KEEP.read_text("utf-8").splitlines():
            if line.strip() and not line.startswith("#"):
                name, _, why = line.partition(" ")
                out[name] = why.strip()
    return out


def skill_born(repo: str, skill: str) -> datetime | None:
    """스킬 폴더의 첫 커밋 때."""
    try:
        data = json.loads(
            repos.run(
                ["gh", "api", f"repos/{repo}/commits?path=.agents/skills/{skill}"]
                + ["--paginate", "--jq", "[.[].commit.committer.date] | last"]
            ).splitlines()[-1]
        )
    except (repos.Failed, ValueError, IndexError):
        return None
    return datetime.fromisoformat(data.replace("Z", "+00:00")) if data else None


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
    now = datetime.now(UTC)
    start = now - timedelta(days=days)
    names = names or [HOME, *(r.name for r in repos.load())]
    used, hooks, first = read_log(transcripts(), start)
    found = Found()
    found.span_days = (now - first).days if first else 0
    short_log = found.span_days < days
    sources = {repo: fetch(repo) for repo in names}
    calls = called(list(sources.values()))
    kept = keep()
    all_recipes: dict[str, list[str]] = defaultdict(list)
    for repo, src in sources.items():
        for r in parse(src.justfile):
            born = src.born.get(r.line)
            if born is not None and born > start:
                continue  # 생긴 지 얼마 안 됐다
            all_recipes[r.name].append(repo.split("/")[1])
    for name in sorted(all_recipes):
        if short_log or name in used or name in calls or name in kept:
            continue
        if SAFETY.search(name):
            continue
        where = ", ".join(sorted(all_recipes[name]))
        found.items.append(f"버튼 `just {name}`: 쓴 기록 없음({where})")
    for name, n in sorted(hooks.items()):
        if short_log or n["first"] > start.timestamp():
            continue
        if n["Passed"] and not n["Failed"] and not SAFETY.search(name):
            found.items.append(
                f"pre-commit `{name}`: {int(n['Passed'])}번 돌고 한 번도 걸리지 않음"
            )
    for repo in names:
        short = repo.split("/")[1]
        for skill in skills_without_trials(repo):
            born = skill_born(repo, skill)
            if born is None or born > start:
                continue
            found.items.append(
                f"스킬 `{skill}`({short}): 효과를 잰 기록(trials.json) 없음"
            )
    if short_log:
        found.notes.append(
            f"대화 기록이 {found.span_days}일치뿐이다({days}일 기준). "
            "기록이 짧아 버튼과 훅은 제안하지 않았다."
        )
    found.notes.append(
        f"생긴 지 {days}일이 안 된 것, 스크립트나 다른 버튼이 부르는 것, "
        "unused_keep.txt에 까닭을 적은 것은 넣지 않았다."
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
