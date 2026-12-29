# pyright: reportMissingImports=false
# 의존성은 이 폴더의 pyproject.toml에 있다. 루트 pyright에는 없어 알리지 않는다.
"""Spring Boot(BFF)가 보낸 서버 간 JWT를 검증한다(aind#78, ADR-0012).

BFF는 로그인한 사람 대신 이 서비스를 부를 때 ``Authorization: Bearer <JWT>``를 싣는다
(``ServiceTokens``). 이 서비스는 브라우저와 직접 말하지 않는다.

- 알고리즘은 ES256만 받는다. 헤더의 ``alg``를 믿지 않는다
  (``none``, HS256 혼동을 막는다).
- 키는 ``kid``로 고른다. 키를 바꾸는 동안 옛 키와 새 키를 함께 둔다
  (아래 「키 교체」).
- ``iss``, ``aud``, ``exp``, ``iat``, ``sub``, ``jti``가 다 있어야 한다.
  수명(``exp - iat``)이 5분을 넘으면 거절한다. 시계 차이는 30초까지 봐준다.

키 교체(옛 키 k1 → 새 키 k2):

1. 새 키 쌍 k2를 만든다. 받는 서비스의 ``AUTH_JWT_PUBLIC_KEYS``에
   k2의 공개 키를 더해 배포한다(k1, k2가 함께 통한다).
2. BFF의 서명 키를 k2로 바꾼다(``*_JWT_KEY_ID=k2``, 키체인의 비밀 키).
   이미 나간 k1 토큰은 수명(5분) 안에서 계속 통한다.
3. 수명과 시계 차이(5분 30초)가 지나면 받는 서비스에서 k1을 뺀다.
   k1 토큰은 이제 거절된다.

환경 변수:
    AUTH_JWT_PUBLIC_KEYS  {"k1": "<X.509 DER을 base64>", "k2": "..."}
    AUTH_JWT_ISSUER       BFF의 auth.jwt.issuer(예: <저장소>-web)
    AUTH_JWT_AUDIENCE     이 서비스의 이름(BFF의 auth.jwt.audience, 예: <저장소>-api)
"""

from __future__ import annotations

import base64
import json
import os
from dataclasses import dataclass
from typing import Annotated, Any

import jwt
from cryptography.hazmat.primitives.asymmetric.ec import (
    SECP256R1,
    EllipticCurvePublicKey,
)
from cryptography.hazmat.primitives.serialization import load_der_public_key
from fastapi import Depends, FastAPI, HTTPException, Request

ALGORITHM = "ES256"
MAX_LIFETIME = 300
LEEWAY = 30
REQUIRED = ["iss", "aud", "exp", "iat", "sub", "jti"]


def load_keys(text: str) -> dict[str, EllipticCurvePublicKey]:
    """``{"kid": "base64 DER"}``을 P-256 공개 키로 읽는다.

    다른 곡선이나 종류의 키는 받지 않는다.
    """
    keys: dict[str, EllipticCurvePublicKey] = {}
    for kid, b64 in json.loads(text).items():
        key = load_der_public_key(base64.b64decode(b64))
        if not isinstance(key, EllipticCurvePublicKey) or not isinstance(
            key.curve, SECP256R1
        ):
            raise ValueError(f"{kid}: P-256 공개 키가 아니다")
        keys[kid] = key
    return keys


@dataclass(frozen=True)
class Verifier:
    """받은 토큰을 검증한다."""

    keys: dict[str, EllipticCurvePublicKey]
    issuer: str
    audience: str

    def verify(self, token: str) -> dict[str, Any]:
        """검증한 클레임. 틀리면 ``jwt.InvalidTokenError``."""
        kid = jwt.get_unverified_header(token).get("kid")
        key = self.keys.get(kid) if isinstance(kid, str) else None
        if key is None:
            raise jwt.InvalidTokenError("모르는 키(kid)")
        claims = jwt.decode(
            token,
            key,
            algorithms=[ALGORITHM],
            audience=self.audience,
            issuer=self.issuer,
            leeway=LEEWAY,
            options={"require": REQUIRED},
        )
        if claims["exp"] - claims["iat"] > MAX_LIFETIME:
            raise jwt.InvalidTokenError("수명이 5분을 넘는다")
        return claims


def from_env() -> Verifier:
    """환경 변수로 만든 검증기."""
    return Verifier(
        load_keys(os.environ["AUTH_JWT_PUBLIC_KEYS"]),
        os.environ["AUTH_JWT_ISSUER"],
        os.environ["AUTH_JWT_AUDIENCE"],
    )


def verifier(request: Request) -> Verifier:
    """앱에 둔 검증기(``app.state.verifier``)."""
    return request.app.state.verifier


def caller(request: Request, check: Annotated[Verifier, Depends(verifier)]) -> int:
    """부른 사람의 계정 번호. 토큰이 없거나 틀리면 401."""
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})
    try:
        claims = check.verify(token)
    except jwt.InvalidTokenError:
        raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"}) from None
    return int(claims["sub"])


def create_app(check: Verifier) -> FastAPI:
    """예제 앱. 본인 것만 돌려주는 자료 하나가 있다(ASVS V8.2.2)."""
    app = FastAPI()
    app.state.verifier = check

    @app.get("/whoami")
    def whoami(account: Annotated[int, Depends(caller)]) -> dict[str, int]:
        return {"account": account}

    @app.get("/notes/{owner}")
    def note(owner: int, account: Annotated[int, Depends(caller)]) -> dict[str, int]:
        if owner != account:
            raise HTTPException(403)  # 주소의 번호가 아니라 토큰의 계정으로 본다
        return {"owner": owner}

    return app
