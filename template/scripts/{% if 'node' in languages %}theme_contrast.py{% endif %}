#!/usr/bin/env python3
"""화면 테마의 글자 대비를 밝은 테마와 어두운 테마에서 잰다(WCAG 2, 4.5:1, aind#157).

여우 테마(``fox-theme.css``)를 먼저 읽고, 저장소의 ``index.css``가 덮어쓴 값
(대표색 등)을 그 위에 얹은 뒤 잰다. ``:root``는 밝은 테마, ``.dark``는 어두운
테마다. 어두운 테마에 없는 값은 밝은 테마의 값을 쓴다. 표준 라이브러리만 쓴다.

짝은 화면 코드와 shadcn/ui 부품이 실제로 쓰는 조합이다(ptah ADR-0012의 시험에서
옮김). ``이름/숫자``는 그 비율로 얹는다는 뜻이다(예: ``primary/10``는 10%). 색에
알파가 있으면 두 비율을 곱한다. 바탕 색의 알파는 보지 않는다(ptah 시험과 같다).

    python3 scripts/theme_contrast.py                       # node_dir의 src/를 찾는다
    python3 scripts/theme_contrast.py a/fox-theme.css a/index.css
"""

from __future__ import annotations

import math
import re
import sys
from pathlib import Path

NEED = 4.5
# [글자, 바탕, 바탕 위에 얹은 색]
PAIRS: list[tuple[str, str, str | None]] = [
    ("foreground", "background", None),
    ("foreground", "card", None),
    ("foreground", "muted", None),
    ("foreground", "sidebar", None),
    ("foreground", "sidebar-accent", None),
    ("foreground", "background", "primary/10"),
    ("foreground/70", "sidebar", None),
    ("foreground", "background", "input/50"),
    ("muted-foreground", "background", None),
    ("muted-foreground", "card", None),
    ("muted-foreground", "muted", None),
    ("muted-foreground", "sidebar", None),
    ("muted-foreground", "sidebar-accent", None),
    ("muted-foreground", "background", "primary/10"),
    ("muted-foreground", "background", "muted/60"),
    ("muted-foreground", "background", "input/50"),
    ("primary-foreground", "primary", None),
    ("primary-foreground", "background", "primary/90"),
    ("primary", "background", None),
    ("primary", "card", None),
    ("background", "foreground", None),
    ("warn", "background", None),
    ("warn", "card", None),
    ("warn", "sidebar", None),
    ("warn", "sidebar-accent", None),
    ("warn", "background", "warn/5"),
    ("success", "background", None),
    ("success", "card", None),
    ("success", "sidebar", None),
    ("success", "sidebar-accent", None),
    ("success", "background", "success/10"),
    ("destructive", "background", None),
    ("destructive", "card", None),
    ("destructive", "background", "destructive/10"),
]
BLOCK = re.compile(r"(?m)^(:root|\.dark)\s*\{([^}]*)\}")
VAR = re.compile(r"--([\w-]+)\s*:\s*([^;]+);")
OKLCH = re.compile(
    r"^oklch\(\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*(?:/\s*([\d.]+)(%?))?\s*\)$"
)
Rgba = tuple[float, float, float, float]


def tokens(paths: list[Path]) -> dict[str, dict[str, str]]:
    """파일들의 ``:root``와 ``.dark`` 변수. 뒤 파일이 앞 파일을 덮는다."""
    found: dict[str, dict[str, str]] = {":root": {}, ".dark": {}}
    for path in paths:
        text = re.sub(r"/\*.*?\*/", "", path.read_text("utf-8"), flags=re.S)
        for block, body in BLOCK.findall(text):
            found[block].update({k: v.strip() for k, v in VAR.findall(body)})
    return found


def parse(text: str) -> Rgba:
    """``oklch(L C H / A)``나 ``#rrggbb``를 sRGB(0~1)로. 범위 밖은 자른다."""
    text = text.strip()
    if text.startswith("#") and len(text) == 7:
        r, g, b = (int(text[i : i + 2], 16) / 255 for i in (1, 3, 5))
        return (r, g, b, 1.0)
    m = OKLCH.match(text)
    if not m:
        raise ValueError(f"oklch나 #rrggbb가 아니다: {text}")
    lig, chroma, hue = float(m[1]), float(m[2]), math.radians(float(m[3]))
    alpha = 1.0 if m[4] is None else float(m[4]) / (100 if m[5] else 1)
    a, b = chroma * math.cos(hue), chroma * math.sin(hue)
    l_ = (lig + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (lig - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (lig - 0.0894841775 * a - 1.291485548 * b) ** 3
    lin = (
        4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
        -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
        -0.0041960863 * l_ - 0.7034186147 * m_ + 1.707614701 * s_,
    )

    def gamma(x: float) -> float:
        v = min(1.0, max(0.0, x))
        return 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055

    return (gamma(lin[0]), gamma(lin[1]), gamma(lin[2]), alpha)


def over(top: Rgba, under: Rgba, alpha: float) -> Rgba:
    """위 색을 아래 색에 얹는다(sRGB에서 섞는다)."""
    r, g, b = (top[i] * alpha + under[i] * (1 - alpha) for i in range(3))
    return (r, g, b, 1.0)


def luminance(c: Rgba) -> float:
    """상대 휘도(WCAG 2)."""

    def lin(v: float) -> float:
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])


def contrast(a: Rgba, b: Rgba) -> float:
    """WCAG 2의 대비."""
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def measure(found: dict[str, dict[str, str]]) -> list[tuple[str, str, float]]:
    """테마마다 짝마다 (테마, 짝, 대비)."""
    rows = []
    for block, mode in ((":root", "밝은"), (".dark", "어두운")):
        values = {**found[":root"], **found[block]}

        def paint(name: str, values: dict[str, str] = values) -> tuple[Rgba, float]:
            base, _, part = name.partition("/")
            if base not in values:
                raise ValueError(f"--{base}가 없다")
            c = parse(values[base])
            return c, (float(part) / 100 if part else 1.0) * c[3]

        for text, ground, layer in PAIRS:
            g = paint(ground)[0]
            if layer:
                lc, la = paint(layer)
                g = over(lc, g, la)
            t, ta = paint(text)
            pair = f"{text} / {ground}" + (f" + {layer}" if layer else "")
            rows.append((mode, pair, contrast(over(t, g, ta), g)))
    return rows


def default_paths() -> list[Path]:
    """``.copier-answers.yml``의 node_dir 아래 src/fox-theme.css와 src/index.css."""
    node_dir = "."
    answers = Path(".copier-answers.yml")
    if answers.exists():
        m = re.search(r"(?m)^node_dir:\s*(\S+)", answers.read_text("utf-8"))
        node_dir = m[1].strip("'\"") if m else "."
    src = Path(node_dir) / "src"
    return [p for p in (src / "fox-theme.css", src / "index.css") if p.exists()]


def main(argv: list[str]) -> int:
    """잰 값을 보이고, 하나라도 4.5:1보다 낮으면 1."""
    paths = [Path(a) for a in argv] or default_paths()
    if not paths:
        print("테마 파일이 없어 대비를 재지 않았습니다.")
        return 0
    try:
        rows = measure(tokens(paths))
    except ValueError as e:
        print(f"테마를 읽지 못했습니다: {e}")
        return 1
    low = [r for r in rows if r[2] < NEED]
    for mode, pair, ratio in low:
        print(f"대비 부족 {mode} 테마 {pair}: {ratio:.2f} (기준 {NEED})")
    if low:
        print("색을 고쳐 다시 커밋합니다. 대표색만 덮어쓰는 것이 기본입니다(aind#157).")
        return 1
    print(f"글자 대비 {len(rows)}개 모두 {NEED}:1 이상")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
