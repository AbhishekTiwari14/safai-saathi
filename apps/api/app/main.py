"""FastAPI entrypoint for Safai Saathi."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Generator
from contextlib import asynccontextmanager

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from app.ai.client import GeminiAdapter, GoogleGenAIAdapter
from app.ai.schemas import AssistRequest, AssistResponse
from app.auth import (
    ActorContext,
    JWKSProvider,
    extract_bearer_token,
    resolve_actor,
    verify_access_token,
)
from app.config import Settings, get_settings
from app.db import create_runtime_engine, create_session_factory, yield_session
from app.schemas import (
    ActionCommand,
    ActionResponse,
    CaseDetailComplaintOut,
    CaseDetailResponse,
    CaseListResponse,
    DemoCaseRequest,
    EvidenceOut,
)
from app.services.assist import run_case_assist
from app.services.cases import (
    apply_case_action,
    create_demo_case,
    get_case_detail,
    list_cases,
)
from app.services.evidence import (
    MAX_UPLOAD_BYTES,
    fetch_case_evidence_bytes,
    upload_case_evidence,
)
from app.storage import EvidenceStorage, SupabaseStorageClient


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
    storage_client: EvidenceStorage | None = None,
    ai_adapter: GeminiAdapter | None = None,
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
    resolved_storage = storage_client or SupabaseStorageClient(
        supabase_url=resolved_settings.supabase_url,
        secret_key=resolved_settings.supabase_secret_key,
        bucket=resolved_settings.evidence_bucket,
    )
    resolved_ai_adapter: GeminiAdapter | None = (
        ai_adapter
        if ai_adapter is not None
        else (
            GoogleGenAIAdapter(resolved_settings.gemini_api_key)
            if resolved_settings.gemini_api_key.strip()
            else None
        )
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
    application.state.storage_client = resolved_storage
    application.state.ai_adapter = resolved_ai_adapter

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

    @application.get("/v1/cases", response_model=CaseListResponse)
    def read_cases(
        response: Response,
        q: str | None = Query(default=None, max_length=120),
        stage: str | None = Query(default="OPEN", max_length=24),
        urgency: str | None = Query(default=None, max_length=24),
        actor: ActorContext = Depends(get_actor),
        db: Session = Depends(get_db),
    ) -> CaseListResponse:
        response.headers["Cache-Control"] = "no-store"
        return list_cases(db, actor, q=q, stage=stage, urgency=urgency)

    @application.get("/v1/cases/{case_id}", response_model=CaseDetailResponse)
    def read_case_detail(
        case_id: uuid.UUID,
        response: Response,
        actor: ActorContext = Depends(get_actor),
        db: Session = Depends(get_db),
    ) -> CaseDetailResponse:
        response.headers["Cache-Control"] = "no-store"
        return get_case_detail(db, actor, case_id)

    @application.post("/v1/cases/{case_id}/assist", response_model=AssistResponse)
    async def post_case_assist(
        case_id: uuid.UUID,
        body: AssistRequest,
        response: Response,
        actor: ActorContext = Depends(get_actor),
        db: Session = Depends(get_db),
    ) -> AssistResponse:
        response.headers["Cache-Control"] = "no-store"
        return await run_case_assist(
            db,
            actor,
            case_id,
            body,
            settings=application.state.settings,
            adapter=application.state.ai_adapter,
            storage_client=application.state.storage_client,
        )

    @application.post("/v1/cases/{case_id}/actions", response_model=ActionResponse)
    def post_case_action(
        case_id: uuid.UUID,
        command: ActionCommand,
        response: Response,
        actor: ActorContext = Depends(get_actor),
        db: Session = Depends(get_db),
    ) -> ActionResponse:
        response.headers["Cache-Control"] = "no-store"
        return apply_case_action(db, actor, case_id, command)

    @application.post("/v1/cases/{case_id}/evidence", response_model=EvidenceOut)
    async def post_case_evidence(
        case_id: uuid.UUID,
        response: Response,
        file: UploadFile = File(...),
        kind: str = Form(default="field"),
        actor: ActorContext = Depends(get_actor),
        db: Session = Depends(get_db),
    ) -> EvidenceOut:
        response.headers["Cache-Control"] = "no-store"
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = await file.read(64 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="image_too_large",
                )
            chunks.append(chunk)
        return upload_case_evidence(
            db,
            application.state.storage_client,
            actor,
            case_id,
            raw_bytes=b"".join(chunks),
            kind=kind,
        )

    @application.get("/v1/cases/{case_id}/evidence/{evidence_id}")
    def get_case_evidence(
        case_id: uuid.UUID,
        evidence_id: uuid.UUID,
        actor: ActorContext = Depends(get_actor),
        db: Session = Depends(get_db),
    ) -> Response:
        data, media_type = fetch_case_evidence_bytes(
            db,
            application.state.storage_client,
            actor,
            case_id,
            evidence_id,
        )
        return Response(
            content=data,
            media_type=media_type,
            headers={
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
            },
        )

    @application.post("/v1/demo/cases", response_model=CaseDetailComplaintOut)
    def post_demo_case(
        response: Response,
        body: DemoCaseRequest | None = None,
        actor: ActorContext = Depends(get_actor),
        db: Session = Depends(get_db),
    ) -> CaseDetailComplaintOut:
        if not application.state.settings.demo_mode:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="demo_mode_disabled"
            )
        response.headers["Cache-Control"] = "no-store"
        req = body or DemoCaseRequest()
        return create_demo_case(db, actor, scenario=req.scenario)

    return application


app = create_app()
