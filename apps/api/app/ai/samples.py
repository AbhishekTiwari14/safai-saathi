"""Server-side sample image allowlist for privacy-safe demonstration multimodal review.

This acts as a strict demo privacy boundary: only explicitly allowlisted synthetic
demonstration images (e.g., partial-lane.jpg, clean-lane.jpg) are transmitted for
multimodal visual inference. Arbitrary inspector-uploaded images stay in private
Storage and automatically route through text-only AI review without visual claims.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

from app.services.evidence import validate_and_sanitize_image

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "samples"
SAMPLE_FILENAMES = ("partial-lane.jpg", "clean-lane.jpg")


@lru_cache(maxsize=1)
def get_approved_sample_hashes() -> frozenset[str]:
    hashes: set[str] = set()
    for name in SAMPLE_FILENAMES:
        path = SAMPLES_DIR / name
        if not path.exists():
            continue
        raw = path.read_bytes()
        hashes.add(hashlib.sha256(raw).hexdigest())
        _, _, clean_sha = validate_and_sanitize_image(raw)
        hashes.add(clean_sha)
    return frozenset(hashes)


def is_approved_sample_evidence(evidence_sha256: str, private_path: str) -> bool:
    if private_path.startswith("samples/"):
        return True
    return evidence_sha256 in get_approved_sample_hashes()
