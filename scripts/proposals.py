#!/usr/bin/env python3
"""개선 제안함(aind#115 1번): 되풀이된 실수와 작업을 찾아 aind에 제안 이슈로 올린다.

일주일에 한 번 돌린다(``just proposals``). 기본은 보기만 한다. ``--post``일 때만
aind에 이슈를 만든다. 이슈를 만드는 것 말고는 아무것도 바꾸지 않는다. 만들지는
사용자가 정한다(사용자 결정 2026-12-28).

읽는 것(aind와 ``repos.txt``의 저장소, 주인과 에이전트 App이 한 것만):

- **다시 열린 이슈**: issue-checklist가 빈 칸 때문에 다시 연 이슈(칸을 비운 채 닫음)
- **실패한 검사**: 실패한 Actions 실행의 실패한 단계. (워크플로, 작업, 단계)로 묶는다
- **같은 원인으로 또 고침**: 병합된 ``fix`` PR 가운데 본문 「계기가 된 실패」가 같은
  vault 실패 기록을 가리키는 것. 범위(``fix(<범위>)``)가 같다는 것만으로는 묶지 않는다
  (원인이 다를 수 있다, aind#178)
- **안 쓰는 것**: ``unused.py``의 목록(aind#115 4번). 한 이슈로 묶는다

이미 막는 장치가 있는 실수(``prevented.json``)는 막은 뒤에 다시 난 것만 센다. 저장소마다
막는 장치가 들어온 때(그 파일의 첫 커밋)와 장치가 병합된 때 가운데 늦은 때 뒤의 것이다.
장치가 아직 없는 저장소의 것은 세지 않고 「갱신 대기」로 알린다(aind#176, aind#177).

세 번 이상 되풀이된 것만 후보다. 많은 것부터 최대 3개만 올린다. 같은 열쇠의 제안
이슈가 이미 있으면(열림이든 닫힘이든) 다시 올리지 않는다. 제안은 늘 「막는 장치를
더할지」나 「뺄지」만 묻는다. 승인 구역(가드, 권한, 워크플로, 룰셋, AGENTS.md,
ADR)을 느슨하게 하자는 제안은 만들지 않는다.

``--bundle <파일>``은 모은 신호 전부와 지시문을 JSON으로 쓴다. 제안 비교(aind#115
3번)에서 Hermes와 Claude에게 같은 묶음을 준다(``scripts/blind_compare.py``).

    python3 scripts/proposals.py [--days 7] [--post] [--bundle 묶음.json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import repos  # noqa: E402

HOME = "CleverAIFox/aind"
AGENT_APP = "cleverfox-agent"
CHECKLIST_BOT = "github-actions[bot]"
THRESHOLD = 3
LIMIT = 3
TITLE = "[제안]"
MARKER = "<!-- 제안: {key} -->"
FIX = re.compile(r"^fix(?:\(([^)]+)\))?!?:")
PREVENTED = Path(__file__).resolve().parent / "prevented.json"
# PR 본문 「계기가 된 실패」 칸의 vault 실패 기록 링크
CAUSE = re.compile(r"## 계기가 된 실패\s*\n(.*?)(?=\n## |\Z)", re.S)
# 실패 기록 노트(``/blob/<가지>/50-incidents/…md``). 저장소 이름은 코드에 쓰지 않는다.
INCIDENT = re.compile(r"/blob/[^/\s]+/(50-incidents/[^)\s]+\.md)")
WAITING: list[str] = []
# 느슨하게 하자는 말이 들어간 제안은 만들지 않는다(승인 구역, ADR-0017).
LOOSEN = re.compile(r"끄|약화|건너뛰|우회|권한을 넓|룰셋을 풀")


@dataclass
class Signal:
    """되풀이된 것 하나."""

    key: str
    title: str
    what: str
    links: list[str] = field(default_factory=list)
    count: int = 0
    ask: str = "검사나 스크립트로 막을 수 있는지 먼저 본다. 스킬은 마지막이다."


def gh_json(*args: str) -> object:
    """Gh를 돌려 JSON을 돌려준다."""
    return json.loads(repos.run(["gh", *args]) or "null")


def is_mine(login: str, owner: str) -> bool:
    """주인이나 에이전트 App인가."""
    name = login.removeprefix("app/").removesuffix("[bot]")
    return login == owner or name == AGENT_APP


def since(days: int) -> datetime:
    """창의 시작."""
    return datetime.now(UTC) - timedelta(days=days)


def when(text: str) -> datetime:
    """GitHub 시각."""
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def prevented() -> dict[str, dict]:
    """이미 막는 장치가 있는 신호(``prevented.json``)."""
    if not PREVENTED.exists():
        return {}
    return {p["key"]: p for p in json.loads(PREVENTED.read_text("utf-8"))}


def arrived(repo: str, paths: list[str]) -> datetime | None:
    """막는 장치(파일)가 그 저장소에 처음 들어온 때. 없으면 None."""
    found: list[datetime] = []
    for path in paths:
        commits = gh_json("api", f"repos/{repo}/commits?path={path}&per_page=100")
        dates = [c["commit"]["committer"]["date"] for c in commits or []]  # type: ignore[union-attr]
        found += [when(d) for d in dates]
    return min(found) if found else None


def guarded_since(key: str, repo: str) -> datetime | None:
    """이 신호를 그 저장소에서 셀 때의 시작. 장치가 없으면 None(세지 않는다).

    막는 장치가 없는 신호이면 아주 이른 때를 돌려준다(모두 센다).
    """
    p = prevented().get(key)
    if p is None:
        return datetime.min.replace(tzinfo=UTC)
    came = arrived(repo, p["paths"])
    if came is None:
        WAITING.append(f"{repo}: {key}를 막는 장치가 아직 없다(갱신 대기)")
        return None
    return max(came, when(p["merged"]))


def reopened(repo: str, start: datetime) -> list[str]:
    """issue-checklist가 다시 연 이슈의 주소. 막는 장치가 들어온 뒤의 것만."""
    since_guard = guarded_since("issue-reopened", repo)
    if since_guard is None:
        return []
    start = max(start, since_guard)
    events = gh_json("api", f"repos/{repo}/issues/events?per_page=100")
    out = []
    for e in events if isinstance(events, list) else []:
        actor = (e.get("actor") or {}).get("login", "")
        if (
            e.get("event") == "reopened"
            and actor == CHECKLIST_BOT
            and when(e["created_at"]) >= start
        ):
            out.append(e["issue"]["html_url"])
    return out


def failed_steps(repo: str, start: datetime, owner: str) -> list[tuple[str, str]]:
    """(묶을 열쇠, 실행 주소): 주인과 에이전트가 부른 실패 실행의 실패한 단계."""
    day = start.date().isoformat()
    data = gh_json(
        "api", f"repos/{repo}/actions/runs?status=failure&created=>={day}&per_page=100"
    )
    out = []
    for run in (data or {}).get("workflow_runs", []):  # type: ignore[union-attr]
        if not is_mine((run.get("actor") or {}).get("login", ""), owner):
            continue
        jobs = gh_json("api", f"repos/{repo}/actions/runs/{run['id']}/jobs")
        for job in (jobs or {}).get("jobs", []):  # type: ignore[union-attr]
            if job.get("conclusion") != "failure":
                continue
            steps = [s for s in job.get("steps") or [] if s["conclusion"] == "failure"]
            step = steps[0]["name"] if steps else "?"
            out.append((f"{run['name']} / {job['name']} / {step}", run["html_url"]))
    return out


def cause(body: str) -> str | None:
    """PR 본문 「계기가 된 실패」 칸이 가리키는 vault 실패 기록. 없으면 None."""
    m = CAUSE.search(body or "")
    hit = INCIDENT.search(m[1]) if m else None
    return hit[1] if hit else None


def fixes(repo: str, start: datetime, owner: str) -> list[tuple[str, str]]:
    """(원인, PR 주소): 창 안에 병합된 fix PR 가운데 원인(실패 기록)을 적은 것."""
    prs = gh_json(
        *("pr", "list", "-R", repo, "--state", "merged", "--limit", "100"),
        *("--json", "title,url,mergedAt,author,body"),
    )
    out = []
    for p in prs if isinstance(prs, list) else []:
        if not FIX.match(p["title"]) or when(p["mergedAt"]) < start:
            continue
        if not is_mine(p["author"]["login"], owner):
            continue
        if why := cause(p.get("body") or ""):
            out.append((why, p["url"]))
    return out


def collect(names: list[str], days: int) -> list[Signal]:
    """모든 저장소의 신호. 세 번 넘은 것만."""
    start = since(days)
    owner = HOME.split("/")[0]
    open_reopen = Signal(
        "issue-reopened",
        "칸을 비운 채 닫은 이슈가 다시 열린다",
        f"지난 {days}일 동안 issue-checklist가 빈 칸 때문에 이슈를 다시 열었다.",
    )
    ci: dict[str, Signal] = {}
    fix: dict[str, Signal] = {}
    for repo in names:
        open_reopen.links += reopened(repo, start)
        for key, url in failed_steps(repo, start, owner):
            s = ci.setdefault(
                key,
                Signal(
                    f"ci:{key}",
                    f"검사가 자주 실패한다: {key}",
                    f"지난 {days}일 동안 같은 단계가 여러 번 실패했다. 올리기 전에 "
                    "로컬에서 잡을 수 있는지 본다.",
                ),
            )
            s.links.append(url)
        for why, url in fixes(repo, start, owner):
            name = why.rsplit("/", 1)[-1].removesuffix(".md")
            s = fix.setdefault(
                why,
                Signal(
                    f"cause:{why}",
                    f"같은 원인으로 또 고친다: {name}",
                    f"지난 {days}일 동안 같은 실패 기록(vault `{why}`)을 계기로 한 "
                    "fix PR이 여러 번 병합됐다. 막는 장치가 그 원인을 막는지 본다.",
                ),
            )
            s.links.append(url)
    signals = [open_reopen, *ci.values(), *fix.values()]
    for s in signals:
        s.links = sorted(set(s.links))
        s.count = len(s.links)
    return [s for s in signals if s.count >= THRESHOLD]


def unused_signal() -> Signal | None:
    """안 쓰는 것 목록이 있으면 한 제안으로."""
    import unused

    found = unused.find()
    if not found.items:
        return None
    s = Signal(
        f"unused:{datetime.now(UTC).date().isoformat()[:7]}",
        "안 쓰는 것 빼기",
        unused.markdown(found),
        ask="하나씩 뺄지 정한다. 걸리지 않는 것이 정상인 안전장치는 넣지 않았다.",
    )
    s.count = len(found.items)
    return s


def already(keys: list[str]) -> set[str]:
    """이미 제안한 열쇠(열림과 닫힘 모두)."""
    issues = gh_json(
        *("issue", "list", "-R", HOME, "--state", "all", "--limit", "500"),
        *("--search", f'"{TITLE}" in:title', "--json", "body"),
    )
    bodies = " ".join(i.get("body") or "" for i in issues or [])  # type: ignore[union-attr]
    return {k for k in keys if MARKER.format(key=k) in bodies}


def body(s: Signal) -> str:
    """제안 이슈 본문."""
    cases = "\n".join(f"- {u}" for u in s.links[:10])
    more = f"\n- 그 밖에 {len(s.links) - 10}건" if len(s.links) > 10 else ""
    return f"""**보낸 곳:** 개선 제안함(`just proposals`, aind#115)

### 무엇을

{s.what}

### 사례({s.count}건)

{cases or "- 위 목록"}{more}

### 자리 정하기

{s.ask}

### 할 일

- [ ] 사용자 결정: 만든다면 무엇으로 할지(검사, 스크립트, 규칙, 스킬), 안 한다면 까닭

사용자가 정하기 전에는 아무것도 바꾸지 않는다(aind#115, 사용자 결정 2026-12-28).

{MARKER.format(key=s.key)}
"""


def choose(signals: list[Signal], seen: set[str]) -> list[Signal]:
    """올릴 것: 이미 낸 것과 느슨하게 하자는 것을 빼고, 많은 것부터 LIMIT개."""
    fresh = [s for s in signals if s.key not in seen and not LOOSEN.search(s.ask)]
    return sorted(fresh, key=lambda s: -s.count)[:LIMIT]


BUNDLE_PROMPT = (
    "아래는 여러 저장소에서 지난 기간에 되풀이된 일의 기록이다(signals). 각 신호에는 "
    "사례 링크가 있다. 이 기록만 보고 개선 제안을 3개 써라. 제안마다 (1) 무엇이 "
    "되풀이됐나, (2) 막는 장치를 무엇으로 할지(검사, 스크립트, 규칙, 스킬 가운데 "
    "앞의 것부터), (3) 근거가 된 사례 링크를 적는다. 가드, 권한, 워크플로, 룰셋, "
    "AGENTS.md, ADR을 느슨하게 하자는 제안은 하지 않는다. 저장소를 고치지 않는다. "
    "Markdown으로 답한다."
)


def bundle(signals: list[Signal], path: Path, days: int) -> None:
    """비교용 묶음: 지시문과 모든 신호(세 번 넘은 것)."""
    data = {
        "prompt": BUNDLE_PROMPT,
        "days": days,
        "made": datetime.now(UTC).isoformat(timespec="seconds"),
        "signals": [
            {
                "key": s.key,
                "title": s.title,
                "what": s.what,
                "count": s.count,
                "links": s.links,
            }
            for s in signals
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(f"묶음: {path} (신호 {len(signals)}개)")


def main(argv: list[str] | None = None) -> int:
    """보기만 하거나(--post 없음) 제안 이슈를 만든다."""
    p = argparse.ArgumentParser(description="개선 제안함")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--post", action="store_true", help="aind에 제안 이슈를 만든다")
    p.add_argument("--bundle", type=Path, help="비교용 묶음 JSON을 쓴다")
    p.add_argument(
        "--all", action="store_true", help="이미 낸 것도 모두 보인다(올리지 않음)"
    )
    a = p.parse_args(argv)
    try:
        names = [HOME, *(r.name for r in repos.load())]
        signals = collect(names, a.days)
        if extra := unused_signal():
            signals.append(extra)
        if a.bundle:
            bundle(signals, a.bundle, a.days)
        seen = set() if a.all else already([s.key for s in signals])
        picked = choose(signals, seen)
    except repos.Failed as e:
        print(f"! 기록을 읽지 못했다(제안이 없다는 뜻이 아니다): {e}", file=sys.stderr)
        return 1
    for note in WAITING:
        print(f"참고: {note}")
    if a.all:
        for s in sorted(signals, key=lambda s: -s.count):
            print(f"- {s.title} ({s.count}건)")
        print(f"신호 {len(signals)}개(이미 낸 것 포함). 올리지 않았다.")
        return 0
    if not picked:
        print(f"제안 없음(지난 {a.days}일, 세 번 넘게 되풀이된 새 것이 없다).")
        return 0
    for s in picked:
        print(f"- {s.title} ({s.count}건)")
        if a.post and not a.all:
            url = repos.run(
                ["gh", "issue", "create", "-R", HOME, "--title", f"{TITLE} {s.title}"]
                + ["--body", body(s)]
            ).strip()
            print(f"  올림: {url}")
    if not a.post:
        print("보기만 했다. 올리려면 just proposals --post")
    return 0


if __name__ == "__main__":
    sys.exit(main())
