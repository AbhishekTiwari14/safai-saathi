"""Supabase ES256 JWKS verification and server-side membership resolution."""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from typing import Any

import httpx
import jwt
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import Settings
from app.models import Membership

ALLOWED_JWT_ALGORITHMS = ("ES256",)


class AuthError(HTTPException):
    """Sanitized authentication or authorization failure."""

    def __init__(self, status_code: int, code: str, *, bearer: bool = False) -> None:
        headers = {"WWW-Authenticate": "Bearer"} if bearer else None
        super().__init__(status_code=status_code, detail=code, headers=headers)


@dataclass(frozen=True)
class ActorContext:
    """Verified user identity paired with authoritative DB workspace and role."""

    user_id: uuid.UUID
    workspace_id: uuid.UUID
    workspace_label: str
    role: str
    display_name: str


def _default_fetch_jwks(jwks_url: str) -> dict[str, Any]:
    with httpx.Client(timeout=5.0, follow_redirects=False) as client:
        response = client.get(jwks_url)
        response.raise_for_status()
        payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("keys"), list):
        raise ValueError("Invalid JWKS payload")
    return payload


class JWKSProvider:
    """Thread-safe TTL cache for Supabase JWKS with bounded rotation refresh."""

    def __init__(
        self,
        jwks_url: str,
        *,
        ttl_seconds: int = 300,
        refresh_cooldown_seconds: float = 10.0,
        fetcher: Callable[[str], dict[str, Any]] | None = None,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self.jwks_url = jwks_url
        self.ttl_seconds = ttl_seconds
        self.refresh_cooldown_seconds = refresh_cooldown_seconds
        self._fetcher = fetcher or _default_fetch_jwks
        self._clock = clock
        self._lock = threading.Lock()
        self._keys_by_kid: dict[str, dict[str, Any]] = {}
        self._fetched_at: float | None = None
        self._last_forced_refresh_at: float | None = None

    def _refresh_locked(self, *, now: float, forced: bool) -> None:
        if not self.jwks_url:
            raise AuthError(status.HTTP_503_SERVICE_UNAVAILABLE, "auth_not_configured")
        try:
            payload = self._fetcher(self.jwks_url)
        except AuthError:
            raise
        except Exception as exc:
            raise AuthError(
                status.HTTP_503_SERVICE_UNAVAILABLE, "auth_service_unavailable"
            ) from exc

        keys_by_kid: dict[str, dict[str, Any]] = {}
        for jwk in payload.get("keys", []):
            if not isinstance(jwk, dict):
                continue
            kid = jwk.get("kid")
            if isinstance(kid, str) and kid:
                keys_by_kid[kid] = jwk

        self._keys_by_kid = keys_by_kid
        self._fetched_at = now
        if forced:
            self._last_forced_refresh_at = now

    def get_signing_key(self, kid: str) -> dict[str, Any]:
        with self._lock:
            now = self._clock()
            cache_fresh = (
                self._fetched_at is not None
                and (now - self._fetched_at) < self.ttl_seconds
            )
            if not cache_fresh:
                self._refresh_locked(now=now, forced=False)

            jwk = self._keys_by_kid.get(kid)
            if jwk is not None:
                return jwk

            can_force_refresh = (
                self._last_forced_refresh_at is None
                or (now - self._last_forced_refresh_at) >= self.refresh_cooldown_seconds
            )
            if can_force_refresh:
                self._refresh_locked(now=now, forced=True)
                jwk = self._keys_by_kid.get(kid)
                if jwk is not None:
                    return jwk

        raise AuthError(status.HTTP_401_UNAUTHORIZED, "invalid_token", bearer=True)


def extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise AuthError(status.HTTP_401_UNAUTHORIZED, "missing_token", bearer=True)
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AuthError(status.HTTP_401_UNAUTHORIZED, "invalid_token", bearer=True)
    return token.strip()


def verify_access_token(
    token: str, settings: Settings, jwks_provider: JWKSProvider
) -> uuid.UUID:
    """Validate an ES256 Supabase access token and return its verified user UUID."""
    if not settings.expected_issuer or not settings.supabase_jwt_audience:
        raise AuthError(status.HTTP_503_SERVICE_UNAVAILABLE, "auth_not_configured")

    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise AuthError(
            status.HTTP_401_UNAUTHORIZED, "invalid_token", bearer=True
        ) from exc

    alg = header.get("alg")
    kid = header.get("kid")
    if alg not in ALLOWED_JWT_ALGORITHMS or not isinstance(kid, str) or not kid:
        raise AuthError(status.HTTP_401_UNAUTHORIZED, "invalid_token", bearer=True)

    jwk_dict = jwks_provider.get_signing_key(kid)
    try:
        signing_key = jwt.PyJWK.from_dict(jwk_dict).key
        payload = jwt.decode(
            token,
            signing_key,
            algorithms=list(ALLOWED_JWT_ALGORITHMS),
            audience=settings.supabase_jwt_audience,
            issuer=settings.expected_issuer,
            options={"require": ["exp", "sub", "iss", "aud"]},
            leeway=0,
        )
        return uuid.UUID(str(payload["sub"]))
    except jwt.ExpiredSignatureError as exc:
        raise AuthError(
            status.HTTP_401_UNAUTHORIZED, "token_expired", bearer=True
        ) from exc
    except (jwt.PyJWTError, ValueError, TypeError) as exc:
        raise AuthError(
            status.HTTP_401_UNAUTHORIZED, "invalid_token", bearer=True
        ) from exc


def resolve_actor(db: Session, user_id: uuid.UUID) -> ActorContext:
    """Load server-authoritative workspace membership and role for a verified user."""
    membership = db.execute(
        select(Membership)
        .options(joinedload(Membership.workspace))
        .where(Membership.user_id == user_id)
    ).scalar_one_or_none()

    if membership is None:
        raise AuthError(status.HTTP_403_FORBIDDEN, "membership_not_provisioned")
    if not membership.active:
        raise AuthError(status.HTTP_403_FORBIDDEN, "membership_inactive")

    return ActorContext(
        user_id=membership.user_id,
        workspace_id=membership.workspace_id,
        workspace_label=membership.workspace.label,
        role=membership.role,
        display_name=membership.display_name,
    )
