"""Server-side image validation, EXIF stripping, private upload, and retrieval."""

from __future__ import annotations

import hashlib
import io
import uuid
from datetime import UTC, datetime
from pathlib import Path

from fastapi import HTTPException, status
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import ActorContext
from app.models import Complaint, Evidence
from app.schemas import EvidenceOut
from app.storage import EvidenceStorage, StorageError

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MIN_DIMENSION = 120
MAX_DIMENSION = 4096
MAX_PIXELS = 16_000_000
MAX_OUTPUT_SIDE = 1600
ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
SAMPLES_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "samples"


def validate_and_sanitize_image(raw_bytes: bytes) -> tuple[bytes, str, str]:
    """Decode JPEG/PNG/WebP, enforce bounds, strip EXIF/metadata, and re-encode."""
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="empty_image_file",
        )
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="image_too_large",
        )

    previous_max_pixels = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        try:
            with Image.open(io.BytesIO(raw_bytes)) as probe_img:
                fmt = (probe_img.format or "").upper()
                if fmt not in ALLOWED_FORMATS:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail="unsupported_image_format",
                    )
                probe_img.verify()

            with Image.open(io.BytesIO(raw_bytes)) as src_img:
                width, height = src_img.size
                if (
                    width < MIN_DIMENSION
                    or height < MIN_DIMENSION
                    or width > MAX_DIMENSION
                    or height > MAX_DIMENSION
                ):
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                        detail="invalid_image_dimensions",
                    )

                oriented = ImageOps.exif_transpose(src_img)
                if oriented.mode in ("RGBA", "LA") or (
                    oriented.mode == "P" and "transparency" in oriented.info
                ):
                    rgba = oriented.convert("RGBA")
                    background = Image.new("RGB", rgba.size, (255, 255, 255))
                    background.paste(rgba, mask=rgba.split()[3])
                    rgb = background
                else:
                    rgb = oriented.convert("RGB")

                rgb.thumbnail(
                    (MAX_OUTPUT_SIDE, MAX_OUTPUT_SIDE), Image.Resampling.LANCZOS
                )
                # Build a fresh pixel buffer so no EXIF, GPS, or ICC chunks survive.
                stripped = Image.new("RGB", rgb.size)
                stripped.paste(rgb)

                out_buf = io.BytesIO()
                stripped.save(out_buf, format="JPEG", quality=85, optimize=True)
                clean_bytes = out_buf.getvalue()
        except HTTPException:
            raise
        except (
            UnidentifiedImageError,
            Image.DecompressionBombError,
            OSError,
            ValueError,
        ) as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="corrupt_or_invalid_image",
            ) from exc
    finally:
        Image.MAX_IMAGE_PIXELS = previous_max_pixels

    if len(clean_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="image_too_large",
        )
    digest = hashlib.sha256(clean_bytes).hexdigest()
    return clean_bytes, "image/jpeg", digest


def upload_case_evidence(
    db: Session,
    storage: EvidenceStorage,
    actor: ActorContext,
    case_id: uuid.UUID,
    *,
    raw_bytes: bytes,
    kind: str = "field",
) -> EvidenceOut:
    if kind not in {"field", "intake"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="invalid_evidence_kind",
        )

    complaint = db.execute(
        select(Complaint).where(
            Complaint.id == case_id,
            Complaint.workspace_id == actor.workspace_id,
        )
    ).scalar_one_or_none()
    if complaint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="case_not_found"
        )
    if kind == "field" and complaint.stage != "FIELD":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="evidence_upload_not_allowed_in_stage",
        )

    clean_bytes, media_type, sha256 = validate_and_sanitize_image(raw_bytes)
    evidence_id = uuid.uuid4()
    object_path = f"ws/{actor.workspace_id}/cases/{complaint.id}/{evidence_id}.jpg"

    try:
        storage.upload_object(object_path, clean_bytes, media_type)
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="storage_unavailable",
        ) from exc

    now = datetime.now(UTC)
    row = Evidence(
        id=evidence_id,
        complaint_id=complaint.id,
        kind=kind,
        private_path=object_path,
        sha256=sha256,
        media_type=media_type,
        byte_count=len(clean_bytes),
        uploaded_by=actor.user_id,
        created_at=now,
    )
    try:
        db.add(row)
        db.commit()
        db.refresh(row)
    except Exception:
        db.rollback()
        storage.delete_object(object_path)
        raise

    return EvidenceOut(
        id=str(row.id),
        complaintId=str(row.complaint_id),
        kind=row.kind,
        mediaType=row.media_type,
        byteCount=row.byte_count,
        sha256=row.sha256,
        createdAt=row.created_at,
    )


def fetch_case_evidence_bytes(
    db: Session,
    storage: EvidenceStorage,
    actor: ActorContext,
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
) -> tuple[bytes, str]:
    row = db.execute(
        select(Evidence)
        .join(Complaint, Complaint.id == Evidence.complaint_id)
        .where(
            Evidence.id == evidence_id,
            Evidence.complaint_id == case_id,
            Complaint.workspace_id == actor.workspace_id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="evidence_not_found"
        )

    if row.private_path.startswith("samples/"):
        sample_name = (
            "partial-lane.jpg"
            if ("ss-110" in row.private_path or "ss-111" in row.private_path)
            else "clean-lane.jpg"
        )
        sample_path = SAMPLES_DIR / sample_name
        if sample_path.exists():
            return sample_path.read_bytes(), "image/jpeg"
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="evidence_not_found"
        )

    try:
        data, content_type = storage.download_object(row.private_path)
        return data, row.media_type or content_type
    except StorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="storage_unavailable",
        ) from exc
