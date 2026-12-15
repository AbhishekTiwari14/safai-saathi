"""Unit tests for ES256 JWKS verification, membership authorization, and CORS."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.auth import JWKSProvider
from app.config import Settings
from app.main import create_app


def _make_ec_key_and_jwk(kid: str) -> tuple[ec.EllipticCurvePrivateKey, dict]:
    private_key = ec.generate_private_key(ec.SECP256R1())
    jwk_dict = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(private_key.public_key()))
    jwk_dict["kid"] = kid
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "ES256"
    return private_key, jwk_dict


def _make_settings() -> Settings:
    return Settings(
        web_origin="http://localhost:3000,https://safai-saathi.vercel.app",
        supabase_url="https://demo-project.supabase.co",
        supabase_jwt_audience="authenticated",
        database_url="",
        ai_enabled=False,
        demo_mode=True,
    )


def _sign_es256(
    private_key: ec.EllipticCurvePrivateKey,
    *,
    kid: str,
    sub: str,
    iss: str = "https://demo-project.supabase.co/auth/v1",
    aud: str = "authenticated",
    exp_delta: timedelta = timedelta(minutes=10),
) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": sub,
        "iss": iss,
        "aud": aud,
        "exp": int((now + exp_delta).timestamp()),
        "iat": int(now.timestamp()),
    }
    return jwt.encode(payload, private_key, algorithm="ES256", headers={"kid": kid})


def _fake_session_factory(memberships: dict[uuid.UUID, object]):
    class _Result:
        def __init__(self, value):
            self._value = value

        def scalar_one_or_none(self):
            return self._value

    class _FakeSession:
        def execute(self, statement):
            # Extract bound user_id parameter from compiled SQLAlchemy whereclause.
            compiled = statement.compile()
            user_id = next(iter(compiled.params.values()))
            return _Result(memberships.get(user_id))

        def close(self):
            return None

    return lambda: _FakeSession()


def test_me_requires_valid_bearer_token():
    priv, jwk = _make_ec_key_and_jwk("kid-1")
    jwks = JWKSProvider(
        "https://demo-project.supabase.co/auth/v1/.well-known/jwks.json",
        fetcher=lambda _: {"keys": [jwk]},
    )
    app = create_app(
        _make_settings(),
        session_factory=_fake_session_factory({}),
        jwks_provider=jwks,
    )
    client = TestClient(app)

    assert client.get("/v1/me").status_code == 401
    assert (
        client.get("/v1/me", headers={"Authorization": "Basic abc"}).status_code == 401
    )
    assert (
        client.get("/v1/me", headers={"Authorization": "Bearer not-a-jwt"}).status_code
        == 401
    )

    expired = _sign_es256(
        priv, kid="kid-1", sub=str(uuid.uuid4()), exp_delta=timedelta(seconds=-5)
    )
    resp = client.get("/v1/me", headers={"Authorization": f"Bearer {expired}"})
    assert resp.status_code == 401
    assert resp.json()["detail"] == "token_expired"


def test_me_rejects_bad_signature_alg_issuer_and_audience():
    priv, jwk = _make_ec_key_and_jwk("kid-1")
    other_priv, _ = _make_ec_key_and_jwk("kid-1")
    jwks = JWKSProvider(
        "https://demo-project.supabase.co/auth/v1/.well-known/jwks.json",
        fetcher=lambda _: {"keys": [jwk]},
    )
    app = create_app(
        _make_settings(),
        session_factory=_fake_session_factory({}),
        jwks_provider=jwks,
    )
    client = TestClient(app)
    uid = str(uuid.uuid4())

    wrong_sig = _sign_es256(other_priv, kid="kid-1", sub=uid)
    assert (
        client.get(
            "/v1/me", headers={"Authorization": f"Bearer {wrong_sig}"}
        ).status_code
        == 401
    )

    wrong_iss = _sign_es256(priv, kid="kid-1", sub=uid, iss="https://evil.example/auth")
    assert (
        client.get(
            "/v1/me", headers={"Authorization": f"Bearer {wrong_iss}"}
        ).status_code
        == 401
    )

    wrong_aud = _sign_es256(priv, kid="kid-1", sub=uid, aud="anon")
    assert (
        client.get(
            "/v1/me", headers={"Authorization": f"Bearer {wrong_aud}"}
        ).status_code
        == 401
    )

    hs256 = jwt.encode(
        {
            "sub": uid,
            "iss": "https://demo-project.supabase.co/auth/v1",
            "aud": "authenticated",
            "exp": int((datetime.now(UTC) + timedelta(minutes=5)).timestamp()),
        },
        "shared-secret-key-with-at-least-32-bytes",
        algorithm="HS256",
        headers={"kid": "kid-1"},
    )
    assert (
        client.get("/v1/me", headers={"Authorization": f"Bearer {hs256}"}).status_code
        == 401
    )


def test_jwks_caches_and_handles_key_rotation():
    priv1, jwk1 = _make_ec_key_and_jwk("kid-1")
    priv2, jwk2 = _make_ec_key_and_jwk("kid-2")
    fetcher = Mock(side_effect=[{"keys": [jwk1]}, {"keys": [jwk1, jwk2]}])
    now = [100.0]
    jwks = JWKSProvider(
        "https://demo-project.supabase.co/auth/v1/.well-known/jwks.json",
        ttl_seconds=300,
        refresh_cooldown_seconds=10.0,
        fetcher=fetcher,
        clock=lambda: now[0],
    )

    uid = uuid.uuid4()
    ws_id = uuid.uuid4()
    membership = SimpleNamespace(
        user_id=uid,
        workspace_id=ws_id,
        role="inspector",
        display_name="निरीक्षक राजेश शर्मा",
        active=True,
        workspace=SimpleNamespace(id=ws_id, label="गोमती नगर · वार्ड 14"),
    )
    app = create_app(
        _make_settings(),
        session_factory=_fake_session_factory({uid: membership}),
        jwks_provider=jwks,
    )
    client = TestClient(app)

    tok1 = _sign_es256(priv1, kid="kid-1", sub=str(uid))
    assert (
        client.get("/v1/me", headers={"Authorization": f"Bearer {tok1}"}).status_code
        == 200
    )
    assert (
        client.get("/v1/me", headers={"Authorization": f"Bearer {tok1}"}).status_code
        == 200
    )
    assert fetcher.call_count == 1

    # Advance beyond cooldown and present a rotated kid.
    now[0] = 120.0
    tok2 = _sign_es256(priv2, kid="kid-2", sub=str(uid))
    assert (
        client.get("/v1/me", headers={"Authorization": f"Bearer {tok2}"}).status_code
        == 200
    )
    assert fetcher.call_count == 2

    # Unknown kid within cooldown must reject without hammering JWKS.
    tok3 = _sign_es256(priv2, kid="kid-unknown", sub=str(uid))
    assert (
        client.get("/v1/me", headers={"Authorization": f"Bearer {tok3}"}).status_code
        == 401
    )
    assert fetcher.call_count == 2


def test_me_enforces_server_membership_and_workspace_isolation():
    priv, jwk = _make_ec_key_and_jwk("kid-1")
    jwks = JWKSProvider(
        "https://demo-project.supabase.co/auth/v1/.well-known/jwks.json",
        fetcher=lambda _: {"keys": [jwk]},
    )

    inspector_id = uuid.uuid4()
    field_id = uuid.uuid4()
    inactive_id = uuid.uuid4()
    unprovisioned_id = uuid.uuid4()
    ws_a = uuid.uuid4()
    ws_b = uuid.uuid4()

    memberships = {
        inspector_id: SimpleNamespace(
            user_id=inspector_id,
            workspace_id=ws_a,
            role="inspector",
            display_name="निरीक्षक राजेश शर्मा",
            active=True,
            workspace=SimpleNamespace(id=ws_a, label="गोमती नगर · वार्ड 14"),
        ),
        field_id: SimpleNamespace(
            user_id=field_id,
            workspace_id=ws_b,
            role="field",
            display_name="सफाई कर्मी अमित वर्मा",
            active=True,
            workspace=SimpleNamespace(id=ws_b, label="इंदिरा नगर · वार्ड 22"),
        ),
        inactive_id: SimpleNamespace(
            user_id=inactive_id,
            workspace_id=ws_a,
            role="inspector",
            display_name="निष्क्रिय खाता",
            active=False,
            workspace=SimpleNamespace(id=ws_a, label="गोमती नगर · वार्ड 14"),
        ),
    }
    app = create_app(
        _make_settings(),
        session_factory=_fake_session_factory(memberships),
        jwks_provider=jwks,
    )
    client = TestClient(app)

    # Unprovisioned & inactive users are rejected even with valid JWTs.
    unprov_tok = _sign_es256(priv, kid="kid-1", sub=str(unprovisioned_id))
    r_unprov = client.get("/v1/me", headers={"Authorization": f"Bearer {unprov_tok}"})
    assert r_unprov.status_code == 403
    assert r_unprov.json()["detail"] == "membership_not_provisioned"

    inact_tok = _sign_es256(priv, kid="kid-1", sub=str(inactive_id))
    r_inact = client.get("/v1/me", headers={"Authorization": f"Bearer {inact_tok}"})
    assert r_inact.status_code == 403
    assert r_inact.json()["detail"] == "membership_inactive"

    # Client-supplied role/workspace headers cannot override server-side membership.
    field_tok = _sign_es256(priv, kid="kid-1", sub=str(field_id))
    r_field = client.get(
        "/v1/me",
        headers={
            "Authorization": f"Bearer {field_tok}",
            "X-Role": "inspector",
            "X-Workspace-Id": str(ws_a),
        },
    )
    assert r_field.status_code == 200
    assert r_field.headers["cache-control"] == "no-store"
    assert r_field.json() == {
        "userId": str(field_id),
        "displayName": "सफाई कर्मी अमित वर्मा",
        "role": "field",
        "workspace": {"id": str(ws_b), "label": "इंदिरा नगर · वार्ड 22"},
    }

    insp_tok = _sign_es256(priv, kid="kid-1", sub=str(inspector_id))
    r_insp = client.get("/v1/me", headers={"Authorization": f"Bearer {insp_tok}"})
    assert r_insp.status_code == 200
    assert r_insp.json()["workspace"]["id"] == str(ws_a)
    assert r_insp.json()["role"] == "inspector"


def test_cors_allows_exact_origins_and_rejects_disallowed():
    jwks = JWKSProvider(
        "https://demo-project.supabase.co/auth/v1/.well-known/jwks.json",
        fetcher=lambda _: {"keys": []},
    )
    app = create_app(
        _make_settings(),
        session_factory=_fake_session_factory({}),
        jwks_provider=jwks,
    )
    client = TestClient(app)

    allowed = client.options(
        "/v1/me",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:3000"

    disallowed = client.options(
        "/v1/me",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert disallowed.headers.get("access-control-allow-origin") is None

    with pytest.raises(ValueError):
        Settings(
            web_origin="*",
            supabase_url="https://demo-project.supabase.co",
            supabase_jwt_audience="authenticated",
            database_url="",
        ).allowed_origins
