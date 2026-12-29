"""강제 종료 시험 틀의 예제(aind#182).

원본을 저장소 밖(store/)에 올리고, 다 올린 뒤 원본을 지운다.

바르게 짠 판이 기본이다. 환경 변수 ``DEFECT``로 ADR-0022의 원인 하나씩을 일부러 넣는다.

- ``volatile_record``: 진행 기록을 비워지는 폴더(work/)에 둔다(원인 1)
- ``unknown_is_failure``: 다시 켜면 덜 끝난 일을 실패로 단정해 올린 것을 지운다(원인 2)
- ``believe_deleted``: 고른 파일만 지우고 다시 세지 않아 ``._*``가 남는다(원인 3)
- ``ledger``: 올리기 전에 "올렸다"고 적고, 다시 켜면 그 장부만 믿는다(원인 4)
- ``delete_first``: 원본을 먼저 지우고 올린다(저장 순서 규칙 4)
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from crash_test import point  # pyright: ignore[reportMissingImports] - 틀이 넣는다

VOLATILE = ["work"]
DEFECT = os.environ.get("DEFECT", "")
HIDDEN = (".DS_Store",)


def _record(root: Path) -> Path:
    where = "work" if DEFECT == "volatile_record" else "state"
    return root / where / "job.json"


def _write(path: Path, data: bytes) -> None:
    """임시 이름으로 쓰고 디스크에 내린 뒤 이름을 바꾼다."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f".{path.name}.part")
    with part.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(part, path)


def _save(root: Path, rec: dict) -> None:
    _write(_record(root), json.dumps(rec, ensure_ascii=False).encode())


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def setup(root: Path) -> None:
    """원본 셋과 macOS가 만든 짝 파일."""
    src = root / "in"
    src.mkdir(parents=True)
    for name in ("a.txt", "b.txt", "c.txt"):
        (src / name).write_text(f"{name} 내용")
    (src / "._a.txt").write_bytes(b"apple double")
    (src / ".DS_Store").write_bytes(b"finder")


def _upload(root: Path, name: str, data: bytes) -> None:
    """저장소 밖에 올린다. 중간 파일은 work/에 둔다."""
    stage = root / "work" / name
    _write(stage, data)
    point(f"{name} 올리기 앞")
    (root / "store").mkdir(exist_ok=True)
    os.replace(stage, root / "store" / name)
    point(f"{name} 올리기 뒤")


def _delete(root: Path, path: Path) -> None:
    point(f"{path.name} 지우기 앞")
    path.unlink(missing_ok=True)
    point(f"{path.name} 지우기 뒤")


def run(root: Path) -> None:
    """기록을 먼저 적고, 나머지는 다시 켰을 때와 같은 길로 한다."""
    src = root / "in"
    names = sorted(p.name for p in src.iterdir() if not p.name.startswith("."))
    sums = {n: _sha((src / n).read_bytes()) for n in names}
    rec = {"files": names, "sha": sums, "stage": "upload", "done": []}
    _save(root, rec)
    if DEFECT == "delete_first":
        for n in names:
            data = (src / n).read_bytes()
            _delete(root, src / n)
            _upload(root, n, data)
    _resume(root, rec)


def _resume(root: Path, rec: dict) -> None:
    src, store = root / "in", root / "store"
    if rec["stage"] == "upload":
        for n in rec["files"]:
            if DEFECT == "ledger":
                if n in rec["done"]:
                    continue  # 장부만 믿는다
                rec["done"].append(n)
                _save(root, rec)  # 올리기 전에 "올렸다"고 적는다
                _upload(root, n, (src / n).read_bytes())
                continue
            have = store / n
            if have.exists() and _sha(have.read_bytes()) == rec["sha"][n]:
                continue  # 실물을 보고 이미 올라갔으면 건너뛴다
            if (src / n).exists():
                _upload(root, n, (src / n).read_bytes())
        rec["stage"] = "delete"
        _save(root, rec)
    if rec["stage"] == "delete":
        if DEFECT != "ledger":
            for n in rec["files"]:  # 지우기 전에 올린 것을 실물로 대조한다
                have = store / n
                if not have.exists() or _sha(have.read_bytes()) != rec["sha"][n]:
                    raise RuntimeError(f"{n}이 올라가지 않았다. 원본을 지우지 않는다")
        for n in rec["files"]:
            _delete(root, src / n)
        if DEFECT != "believe_deleted":
            for extra in [*(f"._{n}" for n in rec["files"]), *HIDDEN]:
                _delete(root, src / extra)
            left = sorted(p.name for p in src.iterdir())  # 다시 센다
            if left:
                raise RuntimeError(f"다 지우지 못함: {left}")
        _record(root).unlink()


def recover(root: Path) -> None:
    """다시 켰을 때: 덜 끝난 일을 이어 한다."""
    path = _record(root)
    if not path.exists():
        return
    rec = json.loads(path.read_text())
    if DEFECT == "unknown_is_failure":
        for n in rec["files"]:  # 꺼진 까닭을 모르는데 실패로 보고 올린 것을 지운다
            (root / "store" / n).unlink(missing_ok=True)
        path.unlink()
        return
    _resume(root, rec)


def state(root: Path) -> dict:
    """끝 결과: 남은 원본, 올라간 것, 남은 기록."""

    def tree(p: Path) -> dict[str, str]:
        if not p.exists():
            return {}
        return {f.name: f.read_text() for f in sorted(p.iterdir()) if f.is_file()}

    return {
        "in": sorted(tree(root / "in")),
        "store": tree(root / "store"),
        "record": _record(root).exists(),
    }


def expect(root: Path) -> list[str]:
    """끝나면 원본 폴더가 비고, 원본 셋이 모두 올라가 있다."""
    out = []
    left = (
        sorted(p.name for p in (root / "in").iterdir())
        if (root / "in").exists()
        else []
    )
    if left:
        out.append(f"원본 폴더에 남음: {left}")
    for n in ("a.txt", "b.txt", "c.txt"):
        if not (root / "store" / n).exists():
            out.append(f"올라가지 않음: {n}")
    return out
