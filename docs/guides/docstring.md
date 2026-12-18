# 코드 주석과 문서 주석

언어마다 그 언어의 사실상 표준을 따른다. 타입은 타입 표기에 두고 주석에서 반복하지 않는다.

## Python

[PEP 257](https://peps.python.org/pep-0257/) + Google 스타일. ruff의 `D` 규칙(`convention = "google"`)이 검사한다.

```python
def find_conflicts(ordinance_id: str, *, strict: bool = False) -> list[Conflict]:
    """조례와 상위 법령의 어긋남을 찾는다.

    Args:
        ordinance_id: 조례 식별자.
        strict: 참이면 확인 필요 항목도 어긋남으로 본다.

    Returns:
        찾은 어긋남 목록. 없으면 빈 목록.

    Raises:
        NotFoundError: 조례가 없을 때.
    """
```

## Java

공개 API에 Javadoc을 쓴다. 형식은 google-java-format(Spotless)이 맞춘다.

## TypeScript

공개 함수와 컴포넌트에 TSDoc을 쓴다.
