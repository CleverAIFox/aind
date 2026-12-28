#!/usr/bin/env python3
"""``just milestone <버전> [설명]``: 마일스톤을 만든다. 이미 있으면 그대로 둔다.

aind와 템플릿이 같은 파일을 쓴다(aind#114). 이슈 배정은
``gh issue edit <번호> --milestone <버전>``. 표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import subprocess
import sys

API = "repos/{owner}/{repo}/milestones"


def main(argv: list[str]) -> int:
    """명령줄 입구. 인자: 버전, 설명(선택)."""
    if not argv or len(argv) > 2:
        print("쓰는 법: just milestone <버전> [설명]", file=sys.stderr)
        return 2
    version, desc = argv[0], (argv[1] if len(argv) > 1 else "")
    titles = subprocess.run(
        ["gh", "api", f"{API}?state=all", "--paginate", "--jq", ".[].title"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    if version in titles:
        print(f"마일스톤 {version} 이 이미 있습니다.")
        return 0
    jq = '"마일스톤 \\(.title) 을 만들었습니다: \\(.html_url)"'
    cmd = ["gh", "api", "-X", "POST", API, "-f", f"title={version}"]
    cmd += ["-f", f"description={desc}", "--jq", jq]
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
