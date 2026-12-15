"""FastAPI entrypoint for Safai Saathi."""

from __future__ import annotations

from collections.abc import AsyncIterator, Generator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from app.auth import (
    ActorContext,
    JWKSProvider,
    extract_bearer_token,
    resolve_actor,
    verify_access_token,
)
from app.config import Settings, get_settings
from app.db import create_runtime_engine, create_session_factory, yield_session
from app.graph_smoke import run_smoke


class WorkspaceSummary(BaseModel):
    id: str
    label: str


class MeResponse(BaseModel):
    userId: str
    displayName: str
    role: str
    workspace: WorkspaceSummary


def create_app(
    settings: Settings | None = None,
    *,
    session_factory: sessionmaker[Session] | None = None,
    jwks_provider: JWKSProvider | None = None,
) -> FastAPI:
    resolved_settings = settings or get_settings()
    owns_engine = session_factory is None
    engine = (
        create_runtime_engine(resolved_settings.database_url)
        if owns_engine and resolved_settings.database_url
        else None
    )
    resolved_factory = (
        session_factory
        if session_factory is not None
        else (create_session_factory(engine) if engine is not None else None)
    )
    resolved_jwks = jwks_provider or JWKSProvider(
        resolved_settings.jwks_url,
        ttl_seconds=resolved_settings.jwks_cache_ttl_seconds,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    application = FastAPI(title="Safai Saathi", lifespan=lifespan)
    application.state.settings = resolved_settings
    application.state.session_factory = resolved_factory
    application.state.jwks_provider = resolved_jwks

    allowed_origins = resolved_settings.allowed_origins
    if allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=allowed_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
        )

    def get_db() -> Generator[Session, None, None]:
        factory = application.state.session_factory
        if factory is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="database_not_configured",
            )
        yield from yield_session(factory)

    def get_actor(
        authorization: str | None = Header(default=None),
        db: Session = Depends(get_db),
    ) -> ActorContext:
        token = extract_bearer_token(authorization)
        user_id = verify_access_token(
            token, application.state.settings, application.state.jwks_provider
        )
        return resolve_actor(db, user_id)

    @application.get("/health")
    def health(response: Response) -> dict[str, str]:
        response.headers["Cache-Control"] = "no-store"
        return {"status": "ok"}

    @application.get("/smoke/langgraph")
    def langgraph_smoke(response: Response) -> dict[str, str]:
        response.headers["Cache-Control"] = "no-store"
        return {"status": "ok", "branch": run_smoke("partial")}

    @application.get("/v1/me", response_model=MeResponse)
    def read_me(
        response: Response,
        actor: ActorContext = Depends(get_actor),
    ) -> MeResponse:
        response.headers["Cache-Control"] = "no-store"
        return MeResponse(
            userId=str(actor.user_id),
            displayName=actor.display_name,
            role=actor.role,
            workspace=WorkspaceSummary(
                id=str(actor.workspace_id),
                label=actor.workspace_label,
            ),
        )

    return application


app = create_app()
