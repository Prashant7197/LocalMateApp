from uuid import uuid4

import jwt

from localmate.core.config import Settings
from localmate.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    hash_token,
    new_opaque_token,
    verify_password,
)


def test_password_hash_is_salted_and_verifiable() -> None:
    first = hash_password("a very secure password")
    second = hash_password("a very secure password")
    assert first != second
    assert verify_password("a very secure password", first)
    assert not verify_password("incorrect password", first)
    assert "a very secure password" not in first


def test_access_token_has_expected_security_claims() -> None:
    settings = Settings(environment="test", jwt_secret_key="x" * 48)
    user_id = uuid4()
    token, expires_in = create_access_token(user_id, ["traveller"], settings)
    claims = decode_access_token(token, settings)
    assert claims["sub"] == str(user_id)
    assert claims["type"] == "access"
    assert claims["roles"] == ["traveller"]
    assert expires_in == settings.access_token_minutes * 60
    assert jwt.get_unverified_header(token)["alg"] == "HS256"


def test_opaque_tokens_are_random_and_only_hashes_need_persisting() -> None:
    first = new_opaque_token()
    second = new_opaque_token()
    assert first != second
    assert len(hash_token(first)) == 64
    assert first not in hash_token(first)
