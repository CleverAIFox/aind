"""강제 종료 시험 틀의 예제: 뒤늦게 도착한 커밋(aind#182, ptah#71).

곡 하나를 저장소 밖(store/)에 올리고 DB(db/)에 한 줄을 넣는다. DB의 한 줄은 유일하다.

DB는 커밋을 받은 뒤 답을 돌려주기 전에 꺼질 수 있다. 그러면 보낸 커밋(db/inflight/)이
늦게 도착한다. 이 예제에서는 다음 쓰기가 일어날 때 도착한다. 그래서 다시 켠 뒤 "있나?"를
물으면 "없다"가 나오고, 다시 넣으면 그 직후 앞의 커밋이 도착해 유일 제약에 걸린다.

바르게 짠 판이 기본이다. 환경 변수 ``DEFECT``로 결함을 넣는다.

- ``believe_absent``: 처음 물은 "없다"를 끝까지 믿는다. 다시 넣다가 유일 제약에 걸리면
  거절로 보고 올린 곡을 지운다(저장 순서 규칙 3: 「없다」도 그 순간의 답이다)
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from crash_test import point  # pyright: ignore[reportMissingImports] - 틀이 넣는다

DEFECT = os.environ.get("DEFECT", "")
KEY = "song-1"


class Conflict(Exception):
    """유일 제약에 걸렸다(이미 있다)."""


def _write(path: Path, data: str) -> None:
    """임시 이름으로 쓰고 디스크에 내린 뒤 이름을 바꾼다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f".{path.name}.part")
    with part.open("w") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(part, path)


def _record(root: Path) -> Path:
    return root / "state" / "job.json"


def _save(root: Path, rec: dict) -> None:
    _write(_record(root), json.dumps(rec))


def _deliver(root: Path) -> None:
    """보낸 커밋이 DB에 도착한다."""
    inflight = root / "db" / "inflight"
    if not inflight.exists():
        return
    for sent in sorted(inflight.iterdir()):
        rows = root / "db" / "rows"
        rows.mkdir(parents=True, exist_ok=True)
        os.replace(sent, rows / sent.name)


def _exists(root: Path, key: str) -> bool:
    """DB에 묻는다. 아직 도착하지 않은 커밋은 보이지 않는다."""
    return (root / "db" / "rows" / key).exists()


def _insert(root: Path, key: str) -> None:
    """한 줄을 넣는다: 커밋을 보내고(지점), DB가 받아 답한다."""
    _deliver(root)  # 앞서 보낸 커밋은 다음 쓰기 직전에 도착한다
    if _exists(root, key):
        raise Conflict(key)
    _write(root / "db" / "inflight" / key, "곡")
    point("커밋 보낸 뒤, 답 받기 앞")
    _deliver(root)


def setup(root: Path) -> None:
    """올릴 곡 하나."""
    (root / "in").mkdir(parents=True)
    (root / "in" / f"{KEY}.mp3").write_text("소리")


def _upload(root: Path) -> None:
    store = root / "store"
    store.mkdir(exist_ok=True)
    _write(store / f"{KEY}.mp3", (root / "in" / f"{KEY}.mp3").read_text())


def run(root: Path) -> None:
    """올리고, 결과를 모르는 시도가 있었다고 먼저 적은 뒤 DB에 넣는다."""
    _save(root, {"stage": "upload"})
    _upload(root)
    point("올린 뒤")
    _save(root, {"stage": "commit"})  # 지금부터는 결과를 모르는 시도가 있다
    try:
        _insert(root, KEY)
    except Conflict:
        # 결과를 모르는 시도가 없던 처음 시도의 거절은 바로 거절이다
        (root / "store" / f"{KEY}.mp3").unlink()
        _record(root).unlink()
        return
    _record(root).unlink()


def recover(root: Path) -> None:
    """다시 켰을 때: 덜 끝난 일을 이어 한다."""
    path = _record(root)
    if not path.exists():
        return
    rec = json.loads(path.read_text())
    if rec["stage"] == "upload":
        _upload(root)
        rec["stage"] = "commit"
        _save(root, rec)
    if _exists(root, KEY):  # 먼저 묻는다
        path.unlink()
        return
    try:
        _insert(root, KEY)
    except Conflict:
        if DEFECT == "believe_absent" or not _exists(root, KEY):
            # 결함: 처음 물은 "없다"를 믿고 거절로 끝내며 올린 곡을 지운다
            (root / "store" / f"{KEY}.mp3").unlink(missing_ok=True)
            path.unlink()
            return
        # 결과를 모르는 시도가 있었으니 거절을 받으면 한 번 더 묻는다. 있으면 성공이다
    path.unlink()


def state(root: Path) -> dict:
    """끝 결과: DB의 줄, 올라간 곡, 남은 기록."""
    rows = root / "db" / "rows"
    return {
        "rows": sorted(p.name for p in rows.iterdir()) if rows.exists() else [],
        "store": sorted(p.name for p in (root / "store").iterdir())
        if (root / "store").exists()
        else [],
        "record": _record(root).exists(),
    }


def expect(root: Path) -> list[str]:
    """DB에 줄이 있으면 곡도 있어야 한다(줄만 남고 곡이 없으면 안 된다)."""
    s = state(root)
    if s["rows"] and f"{KEY}.mp3" not in s["store"]:
        return ["DB에는 있는데 올린 곡이 지워짐"]
    return []
