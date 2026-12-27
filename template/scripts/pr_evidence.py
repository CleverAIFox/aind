#!/usr/bin/env python3
"""PR 본문의 필수 칸을 검사한다. 본문은 표준 입력으로 받는다.

- ``## 근거``: 출처·링크. "없음"으로 시작하면 이유를 함께 적는다.
  예: ``없음: 오타 수정``
- ``## 계기가 된 실패``: 재발 방지 PR이면 vault 실패 기록 노트 링크나 vault 이슈 번호를
  적는다. 실패가 계기가 아니면 "없음: 까닭"을 적는다(aind#120).
- ``## 합의에 없던 것``: 사용자와 합의하지 않고 스스로 정한 것을 적는다. 없으면 "없음".
  ``just status``와 ``just release-check``가 모아 보여 준다(aind#112).
- 칸이 없거나 비었으면 실패한다(HTML 주석은 빈 것으로 본다).
- CI의 pr-title 작업과 ``just ship``이 같은 규칙으로 쓴다. 봇 PR은 CI가 건너뛴다.

표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import re
import sys

NEXT_HEADING = re.compile(r"^##\s", re.M)
COMMENT = re.compile(r"<!--.*?-->", re.S)
# vault 노트 링크(…/vault/blob/…), vault 이슈(…/vault/issues/N, vault#N).
VAULT_REF = re.compile(r"vault(/blob/\S+|/issues/\d+|#\d+)")

EVIDENCE = "근거"
CAUSE = "계기가 된 실패"
UNAGREED = "합의에 없던 것"


def section(body: str, title: str) -> str | None:
    """``## <title>`` 칸의 내용. 칸이 없으면 None."""
    m = re.search(rf"^##\s+{re.escape(title)}\s*$", body, re.M)
    if not m:
        return None
    rest = body[m.end() :]
    nxt = NEXT_HEADING.search(rest)
    part = rest[: nxt.start()] if nxt else rest
    return COMMENT.sub("", part).strip()


def evidence(body: str) -> str | None:
    """근거 칸의 내용. 칸이 없으면 None."""
    return section(body, EVIDENCE)


def bare_none(text: str) -> bool:
    """까닭 없이 "없음"만 적었으면 참."""
    return text.startswith("없음") and not re.sub(r"[\s:：\-—()（）,.]", "", text[2:])


def evidence_problem(body: str) -> str | None:
    """근거 칸이 규칙에 어긋나면 그 설명."""
    text = evidence(body)
    if text is None:
        return 'PR 본문에 "## 근거" 칸이 없습니다.'
    if not text:
        return '"## 근거" 칸이 비었습니다. 출처·링크를 적거나 "없음: 이유"를 적습니다.'
    if bare_none(text):
        return '근거가 없으면 이유를 함께 적습니다. 예: "없음: 오타 수정"'
    return None


def cause_problem(body: str) -> str | None:
    """계기가 된 실패 칸이 규칙에 어긋나면 그 설명."""
    text = section(body, CAUSE)
    hint = 'vault 실패 기록 노트 링크, vault 이슈 번호, 또는 "없음: 까닭"'
    if text is None:
        return f'PR 본문에 "## {CAUSE}" 칸이 없습니다. {hint}을 적습니다.'
    if not text:
        return f'"## {CAUSE}" 칸이 비었습니다. {hint}을 적습니다.'
    if text.startswith("없음"):
        if bare_none(text):
            return '실패가 계기가 아니면 까닭을 함께 적습니다. 예: "없음: 새 기능"'
        return None
    if not VAULT_REF.search(text):
        return (
            f'"## {CAUSE}" 칸에 vault 노트 링크나 vault 이슈'
            "(예: CleverAIFox/vault#12)를 적습니다."
        )
    return None


def unagreed_problem(body: str) -> str | None:
    """합의에 없던 것 칸이 없거나 비었으면 그 설명. "없음"만 적어도 된다."""
    text = section(body, UNAGREED)
    hint = '스스로 정한 것을 한 줄에 하나씩 적고, 없으면 "없음"이라고 적습니다.'
    if text is None:
        return f'PR 본문에 "## {UNAGREED}" 칸이 없습니다. {hint}'
    if not text:
        return f'"## {UNAGREED}" 칸이 비었습니다. {hint}'
    return None


def problem(body: str) -> str | None:
    """규칙에 어긋나면 첫 설명, 맞으면 None."""
    for check in (evidence_problem, cause_problem, unagreed_problem):
        if reason := check(body):
            return reason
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
