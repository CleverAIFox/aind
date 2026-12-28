#!/usr/bin/env python3
"""제안 비교(aind#115 3번): 누가 썼는지 가린 두 제안을 사용자가 고른다.

같은 기록 묶음(``just proposals --bundle``)을 Hermes와 Claude에게 따로 주고, 각자
제안 3개를 Markdown 파일로 받는다. 이 스크립트는 그 두 파일만 다룬다. 에이전트를
부르지 않는다(Hermes는 로컬 모델을 쓰므로 사람이 돌린다).

- ``make <Claude 파일> <Hermes 파일>``: 순서를 무작위로 섞어 「가」와 「나」로 이름만
  붙인 비교지(``.tmp/compare/sheet.md``)와 열쇠(``.tmp/compare/key.json``)를 만든다.
  비교지에는 누가 썼는지가 없다. 열쇠는 고르기 전에 열지 않는다.
- ``reveal <가|나>``: 사용자가 고른 쪽을 받아 열쇠를 열고, 고른 쪽이 누구인지 보인다.
  결과를 ``.tmp/compare/result.json``에 남긴다. 분석 노트에 옮겨 적는다.

    python3 scripts/blind_compare.py make claude.md hermes.md
    python3 scripts/blind_compare.py reveal 가
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".tmp/compare"
NAMES = ("가", "나")


def make(claude: Path, hermes: Path) -> int:
    """가린 비교지와 열쇠를 만든다."""
    texts = {"Claude": claude.read_text("utf-8"), "Hermes": hermes.read_text("utf-8")}
    order = ["Claude", "Hermes"]
    if secrets.randbelow(2):
        order.reverse()
    OUT.mkdir(parents=True, exist_ok=True)
    key = dict(zip(NAMES, order, strict=True))
    (OUT / "key.json").write_text(json.dumps(key, ensure_ascii=False), "utf-8")
    parts = ["# 제안 비교(누가 썼는지 가림)", ""]
    for name in NAMES:
        parts += [f"## {name}", "", texts[key[name]].strip(), ""]
    parts += ["고른 쪽: `python3 scripts/blind_compare.py reveal 가` 또는 `나`"]
    (OUT / "sheet.md").write_text("\n".join(parts) + "\n", "utf-8")
    print(f"비교지: {OUT / 'sheet.md'}\n열쇠는 고른 뒤에 연다: {OUT / 'key.json'}")
    return 0


def reveal(pick: str) -> int:
    """고른 쪽이 누구인지 보이고 결과를 남긴다."""
    key = json.loads((OUT / "key.json").read_text("utf-8"))
    who = key[pick]
    result = {
        "picked": pick,
        "author": who,
        "key": key,
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (OUT / "result.json").write_text(json.dumps(result, ensure_ascii=False), "utf-8")
    print(f"고른 쪽 {pick}은 {who}가 썼다. 결과: {OUT / 'result.json'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """명령줄 입구."""
    p = argparse.ArgumentParser(description="가린 제안 비교")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("claude", type=Path)
    m.add_argument("hermes", type=Path)
    r = sub.add_parser("reveal")
    r.add_argument("pick", choices=NAMES)
    a = p.parse_args(argv)
    return make(a.claude, a.hermes) if a.cmd == "make" else reveal(a.pick)


if __name__ == "__main__":
    sys.exit(main())
