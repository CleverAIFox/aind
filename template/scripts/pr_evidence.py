#!/usr/bin/env python3
"""PR 본문의 "## 근거" 칸을 검사한다. 본문은 표준 입력으로 받는다.

- 칸이 없거나 비었으면 실패한다(HTML 주석은 빈 것으로 본다).
- "없음"으로 시작하면 이유를 함께 적어야 한다. 예: ``없음: 오타 수정``
- CI의 pr-title 작업과 ``just ship``이 같은 규칙으로 쓴다. 봇 PR은 CI가 건너뛴다.

표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import re
import sys

HEADING = re.compile(r"^##\s+근거\s*$", re.M)
NEXT_HEADING = re.compile(r"^##\s", re.M)
COMMENT = re.compile(r"<!--.*?-->", re.S)


def evidence(body: str) -> str | None:
    """근거 칸의 내용. 칸이 없으면 None."""
    m = HEADING.search(body)
    if not m:
        return None
    rest = body[m.end() :]
    nxt = NEXT_HEADING.search(rest)
    section = rest[: nxt.start()] if nxt else rest
    return COMMENT.sub("", section).strip()


def problem(body: str) -> str | None:
    """규칙에 어긋나면 그 설명, 맞으면 None."""
    text = evidence(body)
    if text is None:
        return 'PR 본문에 "## 근거" 칸이 없습니다.'
    if not text:
        return '"## 근거" 칸이 비었습니다. 출처·링크를 적거나 "없음: 이유"를 적습니다.'
    if text.startswith("없음") and not re.sub(r"[\s:：\-—()（）,.]", "", text[2:]):
        return '근거가 없으면 이유를 함께 적습니다. 예: "없음: 오타 수정"'
    return None


def main() -> int:
    """표준 입력의 본문을 검사한다. 통과 0, 실패 1."""
    reason = problem(sys.stdin.read())
    if reason:
        print(reason, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
