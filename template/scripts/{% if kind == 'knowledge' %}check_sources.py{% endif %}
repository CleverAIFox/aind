"""출처 낡음 검사. ADR-0011의 링크 검사에 든다(검사 종류를 늘리지 않는다).

하루 5개의 출처 노트를 이름순으로 돌아가며 본다. 순번은 날짜로 계산해 상태 파일을
두지 않는다. 결과는 이슈 하나("출처 낡음 검사")의 본문이고, 전날까지 찾은 미해결
항목은 그 본문에서 이어받는다. 노트는 고치지 않는다.

    python scripts/check_sources.py --report 새본문.md [--previous 옛본문.md]
                                    [--date YYYY-MM-DD]

끝 코드: 0 미해결 없음, 1 미해결 있음, 3 검사기 오류.

무엇을 보나(출처의 확인 날짜 checked와 비교):
    arXiv   새 판(vN)과 철회(withdrawn)      export.arxiv.org API
    DOI     정정·새 판과 철회(updated-by)    api.crossref.org
    웹 문서 수정일(Last-Modified, 문서 안의 수정 날짜). 모르면 checked가 180일 지났나
판결은 바뀌지 않으므로 보지 않는다.

schema.yaml의 freshness로 바꿀 수 있다(모두 선택):
    freshness:
      type: source        # 출처 노트 유형
      url: url            # 주소 필드
      checked: checked    # 확인 날짜 필드
      first: decision     # 이 유형의 노트가 기댄 출처를 위에 둔다
      skip_urls: []       # 더 뺄 주소(정규식)
"""

from __future__ import annotations

import datetime
import email.utils
import importlib.util
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

PER_DAY = 5
STALE_DAYS = 180
TITLE = "출처 낡음 검사"
STATE = re.compile(r"<!-- freshness-state (.*?) -->", re.S)
JUDGMENT_URLS = [r"precInfoP\.do", r"/판례/", r"scourt\.go\.kr/sjudge"]
JUDGMENT_NAME = re.compile(r"판결$")
ARXIV = re.compile(
    r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5}|[a-z\-]+/[0-9]{7})(v\d+)?"
)
DOI = re.compile(r"doi\.org/(10\.[^\s?#]+)", re.I)
# 주소가 없어졌다는 응답. 401·403·429·5xx는 봇 차단이나 일시 장애라 "확인 못 함".
GONE = {404, 410}
RETRACTED = {"retraction", "withdrawal", "removal", "expression_of_concern"}
UA = "aind-check-sources/1 (+https://github.com)"


def load_checker() -> ModuleType:
    """옆에 있는 check_notes.py를 불러온다. 노트 읽기 규칙은 그쪽 하나만 둔다."""
    path = Path(__file__).resolve().with_name("check_notes.py")
    spec = importlib.util.spec_from_file_location("check_notes", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_notes"] = module
    spec.loader.exec_module(module)
    return module


check_notes = load_checker()


@dataclass
class Response:
    """주소 하나를 읽은 결과."""

    status: int
    headers: dict[str, str]
    text: str


Fetch = Callable[[str], Response]


def fetch(url: str) -> Response:
    """주소를 읽는다. 본문은 앞 512KB만."""
    fixtures = os.environ.get("AIND_FETCH_FIXTURES")
    if fixtures:  # 시험용: {주소: {status, headers, body}}
        data = json.loads(Path(fixtures).read_text(encoding="utf-8"))
        if url not in data:
            raise OSError(f"시험 자료에 없는 주소 {url}")
        d = data[url]
        status, headers = d.get("status", 200), d.get("headers", {})
        return Response(status, headers, d.get("body", ""))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=20) as res:
            body = res.read(512 * 1024).decode("utf-8", errors="replace")
            headers = {k.lower(): v for k, v in res.headers.items()}
            return Response(res.status, headers, body)
    except urllib.error.HTTPError as exc:
        return Response(exc.code, {k.lower(): v for k, v in exc.headers.items()}, "")


@dataclass
class Settings:
    """schema.yaml freshness와 기본값."""

    type: str = "source"
    url: str = "url"
    checked: str = "checked"
    first: str = "decision"
    skip_urls: tuple[str, ...] = ()


def settings(schema: dict[str, Any]) -> Settings:
    """schema.yaml에서 설정을 읽는다."""
    raw = schema.get("freshness") or {}
    keys = ("type", "url", "checked", "first")
    s = Settings(**{k: raw[k] for k in keys if k in raw})
    s.skip_urls = tuple(raw.get("skip_urls") or [])
    return s


def as_date(value: Any) -> datetime.date | None:
    """날짜로 바꾼다. 못 바꾸면 None."""
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def candidates(notes: dict[str, Any], s: Settings) -> list[str]:
    """볼 출처 노트 이름(이름순). 주소와 확인 날짜가 있고 판결이 아닌 것."""
    skip = [re.compile(p) for p in [*JUDGMENT_URLS, *s.skip_urls]]
    found = []
    for name, note in notes.items():
        meta = note.meta or {}
        url = str(meta.get(s.url) or "")
        if meta.get("type") != s.type or not url.startswith("https://"):
            continue
        if as_date(meta.get(s.checked)) is None or JUDGMENT_NAME.search(name):
            continue
        if any(p.search(url) for p in skip):
            continue
        found.append(name)
    return sorted(found)


def todays(names: list[str], day: datetime.date) -> list[str]:
    """오늘 볼 출처. 날짜로 순번을 계산해 이름순으로 다섯씩 돌아간다."""
    if len(names) <= PER_DAY:
        return list(names)
    start = (day.toordinal() * PER_DAY) % len(names)
    return [names[(start + i) % len(names)] for i in range(PER_DAY)]


def check_arxiv(ident: str, cited: str | None, checked: datetime.date, get: Fetch):
    """arXiv: 새 판과 철회."""
    res = get(f"https://export.arxiv.org/api/query?id_list={ident}")
    entry = res.text.split("<entry>", 1)[-1] if "<entry>" in res.text else ""
    m = re.search(r"<id>[^<]*?(v\d+)</id>", entry)
    if res.status != 200 or not m:
        return None, f"확인 못 함: arXiv 응답 {res.status}"
    latest = m.group(1)
    comment = re.search(r"<arxiv:comment[^>]*>(.*?)</arxiv:comment>", entry, re.S)
    if comment and re.search(r"withdraw", comment.group(1), re.I):
        return f"arXiv 철회({latest})", None
    updated = as_date((re.search(r"<updated>([^<]+)", entry) or [None, ""])[1])
    if cited and int(latest[1:]) > int(cited[1:]):
        return f"arXiv 새 판 {latest}(인용 {cited})", None
    if not cited and updated and updated > checked:
        return f"arXiv 새 판 {latest}({updated} 갱신)", None
    return None, None


def check_doi(
    doi: str, url: str, checked: datetime.date, day: datetime.date, get: Fetch
):
    """DOI: Crossref updated-by의 정정·새 판과 철회. Crossref에 없으면 웹으로 본다."""
    res = get(f"https://api.crossref.org/works/{doi}")
    if res.status == 404:  # DataCite 등 다른 등록 기관의 DOI
        return check_web(url, checked, day, get)
    if res.status != 200:
        return None, f"확인 못 함: Crossref 응답 {res.status}"
    message = json.loads(res.text).get("message", {})
    found = []
    for up in message.get("updated-by") or []:
        parts = (up.get("updated") or {}).get("date-parts") or [[]]
        when = datetime.date(*parts[0]) if len(parts[0]) == 3 else None
        if when is None or when <= checked:
            continue
        kind = "철회" if up.get("type") in RETRACTED else "정정·새 판"
        found.append(f"DOI {kind}({up.get('type')}, {when})")
    return ("; ".join(found) or None), None


MODIFIED_META = [
    r'<meta[^>]+property=["\']article:modified_time["\']'
    r'[^>]+content=["\']([^"\']+)',
    r'<meta[^>]+name=["\']last-modified["\'][^>]+content=["\']([^"\']+)',
    r'"dateModified"\s*:\s*"([^"]+)"',
]


def modified_date(res: Response) -> datetime.date | None:
    """웹 문서의 수정일. 동적 페이지(Last-Modified가 응답 시각과 같음)는 모름."""
    for pattern in MODIFIED_META:
        m = re.search(pattern, res.text, re.I)
        if m and as_date(m.group(1)):
            return as_date(m.group(1))
    last = res.headers.get("last-modified")
    if not last:
        return None
    try:
        when = email.utils.parsedate_to_datetime(last)
        sent = email.utils.parsedate_to_datetime(res.headers.get("date", last))
    except (TypeError, ValueError):
        return None
    if abs((sent - when).total_seconds()) < 86400 and "date" in res.headers:
        return None
    return when.date()


def check_web(url: str, checked: datetime.date, day: datetime.date, get: Fetch):
    """웹 문서: 수정일을 checked와 비교. 모르면 checked가 180일 지났나."""
    res = get(url)
    if res.status in GONE:
        return f"주소가 응답 {res.status}(없어짐)", None
    if res.status >= 400:
        return None, f"확인 못 함: 응답 {res.status}"
    when = modified_date(res)
    if when is not None:
        if when > checked:
            return f"문서 수정일 {when}이 확인 날짜 {checked}보다 뒤", None
        return None, None
    age = (day - checked).days
    if age > STALE_DAYS:
        return f"수정일 모름, 확인 날짜 {checked}에서 {age}일 지남", None
    return None, None


def check_one(meta: dict[str, Any], s: Settings, day: datetime.date, get: Fetch):
    """출처 하나. (문제, 확인 못 한 이유) 중 하나만 차거나 둘 다 None."""
    url = str(meta[s.url])
    checked = as_date(meta[s.checked])
    assert checked is not None
    try:
        if m := ARXIV.search(url):
            return check_arxiv(m.group(1), m.group(2), checked, get)
        if m := DOI.search(url):
            return check_doi(m.group(1).rstrip("/"), url, checked, day, get)
        return check_web(url, checked, day, get)
    except (OSError, ValueError) as exc:
        return None, f"확인 못 함: {exc.__class__.__name__}"


def dependents(name: str, notes: dict[str, Any]) -> list[str]:
    """그 출처에 기댄 노트(머리 정보 링크나 본문 링크)."""
    found = []
    for other, note in sorted(notes.items()):
        if other == name or note.folder is None:
            continue
        linked = any(name in targets for targets in note.links.values())
        if linked or name in check_notes.body_links(note):
            found.append(other)
    return found


def previous_state(text: str) -> dict[str, dict[str, str]]:
    """옛 이슈 본문에 숨겨 둔 미해결 항목."""
    m = STATE.search(text or "")
    try:
        return json.loads(m.group(1)) if m else {}
    except json.JSONDecodeError:
        return {}


def run(
    root: Path, day: datetime.date, previous: str, get: Fetch = fetch
) -> tuple[str, int]:
    """검사해 (이슈 본문, 미해결 수)를 돌려준다."""
    schema, errs = check_notes.load_schema(root)
    if schema is None:
        raise ValueError("; ".join(errs))
    s = settings(schema)
    notes = check_notes.load_notes(root, schema["scope"])
    for note in notes.values():
        if note.folder is not None and note.meta is not None:
            check_notes.check_note(note, schema, notes)  # 링크 필드를 모은다
    names = candidates(notes, s)
    state = previous_state(previous)
    # 이어받은 항목: 노트가 없어졌거나, 찾은 뒤 다시 확인(checked 갱신)했으면 해결.
    for name in list(state):
        meta = notes[name].meta if name in notes else None
        checked = as_date((meta or {}).get(s.checked))
        found = as_date(state[name].get("found"))
        if name not in names or (checked and found and checked >= found):
            del state[name]
    looked, unknown = todays(names, day), []
    for name in looked:
        problem, why_unknown = check_one(notes[name].meta, s, day, get)
        if problem:
            found = state.get(name, {}).get("found", str(day))
            state[name] = {"found": found, "why": problem}
        else:
            state.pop(name, None)
            if why_unknown:
                unknown.append(f"{notes[name].rel}: {why_unknown}")
    return render(state, notes, s, day, looked, unknown), len(state)


def render(
    state: dict[str, dict[str, str]],
    notes: dict[str, Any],
    s: Settings,
    day: datetime.date,
    looked: list[str],
    unknown: list[str],
) -> str:
    """이슈 본문. 결정 노트가 기댄 출처를 위에 둔다."""
    first, rest = [], []
    for name in sorted(state):
        deps = dependents(name, notes)
        deps.sort(key=lambda n: ((notes[n].meta or {}).get("type") != s.first, n))
        top = any((notes[n].meta or {}).get("type") == s.first for n in deps)
        item = state[name]
        lines = [f"- `{notes[name].rel}`: {item['why']} ({item['found']} 찾음)"]
        lines += [f"  - 기댄 노트: `{notes[n].rel}`" for n in deps] or [
            "  - 기댄 노트: 없음"
        ]
        (first if top else rest).extend(lines)
    out = [
        f"{TITLE}: 미해결 {len(state)}건({day} 기준). "
        f"하루 {PER_DAY}개씩 이름순으로 돌아가며 본다.",
        "노트는 고치지 않는다. 출처를 다시 읽고 노트를 고친 뒤 확인 날짜를 바꾸면 "
        "다음 실행에서 빠진다.",
        "",
    ]
    if first:
        out += [f"## {s.first} 노트가 기댄 출처", "", *first, ""]
    if rest:
        out += ["## 그 밖의 출처", "", *rest, ""]
    seen = [f"- `{notes[n].rel}`" for n in looked] or ["- 없음"]
    out += ["## 오늘 본 출처", "", *seen, ""]
    if unknown:
        out += [
            "## 확인 못 함(다음 차례에 다시 본다)",
            "",
            *[f"- {u}" for u in unknown],
            "",
        ]
    saved = json.dumps(state, ensure_ascii=False, sort_keys=True)
    out.append(f"<!-- freshness-state {saved} -->")
    return "\n".join(out) + "\n"


def main(argv: list[str]) -> int:
    """명령줄 진입점."""
    args = argv[1:]
    opts = dict(zip(args[::2], args[1::2], strict=False))
    known = {"--report", "--previous", "--date"}
    if len(args) % 2 or not set(opts) <= known or "--report" not in opts:
        print("쓰는 법: check_sources.py --report 파일 [--previous 파일]")
        print("        [--date YYYY-MM-DD]")
        return 2
    prev = Path(opts["--previous"]) if "--previous" in opts else None
    previous = prev.read_text(encoding="utf-8") if prev and prev.is_file() else ""
    today = datetime.date.today().isoformat()
    day = datetime.date.fromisoformat(opts.get("--date", today))
    try:
        body, count = run(Path(), day, previous)
    except Exception as exc:  # noqa: BLE001  검사기 오류는 3. 이슈를 건드리지 않는다
        print(f"검사기 오류: {exc.__class__.__name__}: {exc}")
        return 3
    Path(opts["--report"]).write_text(body, encoding="utf-8")
    print(body.split("\n", 1)[0])
    return 1 if count else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
