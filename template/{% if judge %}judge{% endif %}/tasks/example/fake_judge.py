#!/usr/bin/env python3
"""틀을 시험하는 가짜 판정자. 진짜 판정자(로컬 Ollama 등)로 바꾸기 전에 쓴다.

두 정의의 낱말이 절반 넘게 겹치면 "같다", 아니면 "다르다"를 내고, 각 정의의 첫 낱말
셋을 인용한다. 모델을 부르지 않으므로 시험 점수는 틀이 도는지만 보여 준다.
"""

import json
import sys

q = json.load(sys.stdin)
ev = {e["source"]: e["text"] for e in q["evidence"]}
a, b = (set(ev[k].split()) for k in ("a", "b"))
label = "같다" if len(a & b) * 2 > len(a | b) else "다르다"
cites = [{"source": k, "quote": " ".join(ev[k].split()[:3])} for k in ("a", "b")]
print(
    json.dumps(
        {"label": label, "citations": cites, "confidence": 0.5}, ensure_ascii=False
    )
)
