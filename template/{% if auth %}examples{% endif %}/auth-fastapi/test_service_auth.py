# pyright: reportMissingImports=false
# 의존성은 이 폴더의 pyproject.toml에 있다. 루트 pyright에는 없어 알리지 않는다.
"""서버 간 JWT 검증 시험(aind#78).

키 교체, 알고리즘 바꿔치기, 수명, Spring이 만든 토큰을 본다.
"""

from __future__ import annotations

import base64
import json
import os
import time
import uuid
from pathlib import Path

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    PublicFormat,
)
from fastapi.testclient import TestClient
from service_auth import Verifier, create_app, load_keys

ISS, AUD = "demo-web", "demo-api"
K1 = ec.generate_private_key(ec.SECP256R1())
K2 = ec.generate_private_key(ec.SECP256R1())


def public(key: ec.EllipticCurvePrivateKey) -> str:
    """공개 키를 X.509 DER base64로."""
    der = key.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    return base64.b64encode(der).decode()


def mint(
    key: ec.EllipticCurvePrivateKey, kid: str, life: int = 300, **over: object
) -> str:
    """BFF처럼 토큰을 만든다. ``over``로 클레임을 바꾼다."""
    now = int(time.time())
    claims = {
        "iss": ISS,
        "aud": AUD,
        "sub": "7",
        "iat": now,
        "exp": now + life,
        "jti": str(uuid.uuid4()),
        **over,
    }
    return jwt.encode(claims, key, algorithm="ES256", headers={"kid": kid})


def client(*kids: str) -> TestClient:
    """``kids``의 공개 키만 아는 앱."""
    pairs = {"k1": K1, "k2": K2}
    keys = load_keys(json.dumps({k: public(pairs[k]) for k in kids}))
    return TestClient(create_app(Verifier(keys, ISS, AUD)))


def call(c: TestClient, token: str | None, path: str = "/whoami") -> int:
    """부르고 상태 코드를 돌려준다."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return c.get(path, headers=headers).status_code


def test_valid_token_gives_account() -> None:
    """맞는 토큰이면 계정 번호를 준다."""
    c = client("k1")
    r = c.get("/whoami", headers={"Authorization": f"Bearer {mint(K1, 'k1')}"})
    assert r.status_code == 200 and r.json() == {"account": 7}


def test_rotation_overlap_then_old_key_removed() -> None:
    """교체 중에는 옛 키와 새 키가 함께 통하고, 옛 키를 빼면 옛 토큰은 막힌다."""
    old, new = mint(K1, "k1"), mint(K2, "k2")
    before = client("k1")
    assert call(before, old) == 200 and call(before, new) == 401
    during = client("k1", "k2")
    assert call(during, old) == 200 and call(during, new) == 200
    after = client("k2")
    assert call(after, old) == 401 and call(after, new) == 200


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(mint(K1, "k1", aud="other-api"), id="다른 받는 쪽"),
        pytest.param(mint(K1, "k1", iss="evil-web"), id="다른 발급자"),
        pytest.param(mint(K1, "k1", life=-120), id="만료"),
        pytest.param(mint(K1, "k1", life=600), id="수명 5분 넘음"),
        pytest.param(mint(K2, "k1"), id="kid와 다른 키로 서명"),
        pytest.param(mint(K1, "k9"), id="모르는 kid"),
        pytest.param(
            jwt.encode(
                {"iss": ISS, "aud": AUD, "sub": "7"},
                K1,
                algorithm="ES256",
                headers={"kid": "k1"},
            ),
            id="exp·iat·jti 없음",
        ),
        pytest.param(
            jwt.encode(
                {
                    "iss": ISS,
                    "aud": AUD,
                    "sub": "7",
                    "iat": 0,
                    "exp": 2**31,
                    "jti": "x",
                },
                public(K1),
                algorithm="HS256",
                headers={"kid": "k1"},
            ),
            id="공개 키를 비밀로 쓴 HS256",
        ),
        pytest.param(
            jwt.encode(
                {"iss": ISS, "aud": AUD, "sub": "7"},
                "",
                algorithm="none",
                headers={"kid": "k1"},
            ),
            id="alg none",
        ),
        pytest.param("not-a-jwt", id="토큰 아님"),
    ],
)
def test_bad_tokens_are_rejected(token: str) -> None:
    """틀린 토큰은 모두 401."""
    assert call(client("k1"), token) == 401


def test_missing_token_is_rejected() -> None:
    """토큰이 없으면 401."""
    assert call(client("k1"), None) == 401


def test_only_own_data() -> None:
    """남의 번호로는 403."""
    c, token = client("k1"), mint(K1, "k1")
    assert call(c, token, "/notes/7") == 200
    assert call(c, token, "/notes/8") == 403


def test_other_curve_key_is_refused() -> None:
    """P-256이 아닌 키는 설정에서 거절한다."""
    other = ec.generate_private_key(ec.SECP384R1())
    with pytest.raises(ValueError, match="P-256"):
        load_keys(json.dumps({"k1": public(other)}))


CONTRACT = os.environ.get("AUTH_CONTRACT")


@pytest.mark.skipif(
    not CONTRACT, reason="AUTH_CONTRACT(Java 시험이 남긴 토큰)가 있을 때만"
)
def test_token_minted_by_spring_is_accepted() -> None:
    """Java(ServiceTokens)가 만든 토큰을 이 검증기가 받는다(두 쪽의 약속이 같다)."""
    data = json.loads(Path(str(CONTRACT)).read_text())
    keys = load_keys(json.dumps({data["kid"]: data["publicKey"]}))
    check = Verifier(keys, data["issuer"], data["audience"])
    claims = check.verify(data["token"])
    assert claims["sub"] == data["sub"]
