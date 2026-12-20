"""aind의 새 버전을 아직 받지 않은 저장소의 Renovate를 바로 깨운다.

GitHub App(설치 토큰)으로 실행한다. App이 설치된 저장소 가운데
.copier-answers.yml이 aind를 가리키고 최신 태그보다 뒤처진 곳을 찾아,
의존성 대시보드 이슈의 "run again" 체크박스를 체크한다.
체크박스 변경은 저장소 이벤트라 Renovate 앱이 몇 분 안에 작업을 돈다.

릴리스 직후(이벤트)와 정기적으로(조정) 같은 스크립트를 돌린다.
이미 최신이거나, 이미 깨웠거나, 갱신 PR이 열려 있으면 아무것도 하지 않는다.

    GH_TOKEN=... GITHUB_REPOSITORY=owner/aind python scripts/wake_downstream.py
"""

from __future__ import annotations

import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Protocol

API = "https://api.github.com"
RUN_AGAIN = "run again"
DASHBOARD = "Dependency Dashboard"
RENOVATE = "renovate[bot]"
RETRYABLE = {429, 500, 502, 503, 504}


class Client(Protocol):
    """GitHub REST 호출. 시험에서는 가짜로 바꾼다."""

    def get(self, path: str) -> Any:
        """GET. 없으면 None."""
        ...

    def patch(self, path: str, body: dict[str, Any]) -> Any:
        """PATCH."""
        ...


@dataclass
class HttpClient:
    """urllib로 GitHub REST를 부른다. 일시적 실패는 지수 백오프와 지터로 재시도한다."""

    token: str
    retries: int = 3

    def _call(self, method: str, path: str, body: dict[str, Any] | None) -> Any:
        url = path if path.startswith("https://") else API + path
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(self.retries + 1):
            req = urllib.request.Request(url, data=data, method=method)
            req.add_header("Authorization", f"Bearer {self.token}")
            req.add_header("Accept", "application/vnd.github+json")
            req.add_header("X-GitHub-Api-Version", "2022-11-28")
            try:
                with urllib.request.urlopen(req, timeout=10) as res:
                    raw = res.read()
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    return None
                if exc.code not in RETRYABLE or attempt == self.retries:
                    raise
            except (urllib.error.URLError, TimeoutError):
                if attempt == self.retries:
                    raise
            cap = min(30.0, 2.0**attempt)
            time.sleep(cap * (int.from_bytes(os.urandom(2), "big") / 65535))
        return None

    def get(self, path: str) -> Any:
        """GET. 없으면(404) None."""
        return self._call("GET", path, None)

    def patch(self, path: str, body: dict[str, Any]) -> Any:
        """PATCH."""
        return self._call("PATCH", path, body)


def answers(text: str) -> dict[str, str]:
    """.copier-answers.yml에서 맨 위 단순 키만 읽는다(_commit, _src_path)."""
    found: dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(r"^(_commit|_src_path):\s*['\"]?([^'\"\s]+)['\"]?\s*$", line)
        if m:
            found[m.group(1)] = m.group(2)
    return found


def points_to(src: str, template: str) -> bool:
    """_src_path가 이 템플릿 저장소(owner/name)를 가리키나."""
    tail = re.sub(r"\.git$", "", src.rstrip("/")).lower()
    return tail.endswith("github.com/" + template.lower())


def tick_run_again(body: str) -> str | None:
    """대시보드 본문의 "run again" 체크박스를 체크한 본문. 체크할 것이 없으면 None."""
    lines = body.split("\n")
    for i, line in enumerate(lines):
        if RUN_AGAIN in line and "- [ ]" in line:
            lines[i] = line.replace("- [ ]", "- [x]", 1)
            return "\n".join(lines)
    return None


def wake(client: Client, template: str) -> list[str]:
    """뒤처진 저장소를 깨우고 저장소별 결과를 한 줄씩 돌려준다."""
    latest = client.get(f"/repos/{template}/releases/latest")["tag_name"]
    repos: list[str] = []
    page = 1
    while True:
        res = client.get(f"/installation/repositories?per_page=100&page={page}")
        batch = [r["full_name"] for r in res["repositories"]]
        repos += batch
        if len(batch) < 100:
            break
        page += 1

    report: list[str] = []
    for repo in sorted(repos):
        if repo.lower() == template.lower():
            continue
        report.append(f"{repo}: {check_repo(client, repo, template, latest)}")
    return report


def check_repo(client: Client, repo: str, template: str, latest: str) -> str:
    """저장소 하나를 살피고, 필요하면 깨운다. 결과를 한마디로 돌려준다."""
    meta = client.get(f"/repos/{repo}/contents/.copier-answers.yml")
    if meta is None:
        return "건너뜀(copier 답변 파일 없음)"
    found = answers(base64.b64decode(meta["content"]).decode("utf-8"))
    if not points_to(found.get("_src_path", ""), template):
        return "건너뜀(다른 템플릿)"
    if found.get("_commit") == latest:
        return f"최신({latest})"

    pulls = client.get(f"/repos/{repo}/pulls?state=open&per_page=100") or []
    for pr in pulls:
        by_bot = pr["user"]["login"] == RENOVATE
        if by_bot and template.split("/")[1].lower() in pr["title"].lower():
            return f"갱신 PR #{pr['number']} 열려 있음"

    issues = (
        client.get(f"/repos/{repo}/issues?state=open&creator={RENOVATE}&per_page=100")
        or []
    )
    board = next((x for x in issues if x["title"] == DASHBOARD), None)
    if board is None:
        return "경고: 의존성 대시보드 이슈 없음"
    ticked = tick_run_again(board["body"] or "")
    if ticked is None:
        return "이미 깨움(Renovate 작업 대기)"
    client.patch(f"/repos/{repo}/issues/{board['number']}", {"body": ticked})
    return f"깨움({found.get('_commit')} → {latest})"


def main() -> int:
    """명령줄 진입점."""
    token = os.environ.get("GH_TOKEN")
    template = os.environ.get("GITHUB_REPOSITORY")
    if not token or not template:
        print("GH_TOKEN과 GITHUB_REPOSITORY가 필요하다.")
        return 1
    report = wake(HttpClient(token), template)
    for line in report:
        prefix = "::warning::" if "경고" in line else ""
        print(prefix + line)
    if not report:
        print("::warning::App이 설치된 하위 저장소가 없다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
