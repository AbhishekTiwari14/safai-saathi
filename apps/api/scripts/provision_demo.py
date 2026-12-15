"""Provision a fictional demo account in Supabase Auth and safai_saathi.memberships.

Reads privileged credentials from apps/api/.env (or environment) and never prints
passwords, tokens, or connection URLs.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import uuid
from pathlib import Path

import httpx
from dotenv import dotenv_values
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import create_migration_engine
from app.models import Membership, Workspace

API_ROOT = Path(__file__).resolve().parents[1]


def _load_env() -> dict[str, str]:
    merged: dict[str, str] = {}
    for k, v in dotenv_values(API_ROOT / ".env", interpolate=False).items():
        if v is not None:
            merged[k] = v
    for k, v in os.environ.items():
        merged[k] = v
    return merged


def _ensure_supabase_user(
    supabase_url: str,
    secret_key: str,
    email: str,
    password: str,
) -> uuid.UUID:
    headers = {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
        "Content-Type": "application/json",
    }
    base = supabase_url.rstrip("/")
    with httpx.Client(timeout=15.0, follow_redirects=False) as client:
        page = 1
        existing_id: str | None = None
        while True:
            resp = client.get(
                f"{base}/auth/v1/admin/users",
                params={"page": page, "per_page": 100},
                headers=headers,
            )
            resp.raise_for_status()
            users = resp.json().get("users", [])
            for user in users:
                if (user.get("email") or "").lower() == email.lower():
                    existing_id = str(user["id"])
                    break
            if existing_id or len(users) < 100:
                break
            page += 1

        if existing_id:
            upd = client.put(
                f"{base}/auth/v1/admin/users/{existing_id}",
                headers=headers,
                json={"password": password, "email_confirm": True},
            )
            upd.raise_for_status()
            return uuid.UUID(existing_id)

        created = client.post(
            f"{base}/auth/v1/admin/users",
            headers=headers,
            json={
                "email": email,
                "password": password,
                "email_confirm": True,
            },
        )
        created.raise_for_status()
        return uuid.UUID(str(created.json()["id"]))


def _upsert_membership(
    migration_url: str,
    *,
    user_id: uuid.UUID,
    workspace_label: str,
    role: str,
    display_name: str,
) -> tuple[uuid.UUID, uuid.UUID]:
    engine = create_migration_engine(migration_url)
    try:
        with Session(engine) as session:
            workspace = session.execute(
                select(Workspace).where(Workspace.label == workspace_label)
            ).scalar_one_or_none()
            if workspace is None:
                workspace = Workspace(label=workspace_label)
                session.add(workspace)
                session.flush()

            membership = session.execute(
                select(Membership).where(Membership.user_id == user_id)
            ).scalar_one_or_none()
            if membership is None:
                membership = Membership(
                    user_id=user_id,
                    workspace_id=workspace.id,
                    role=role,
                    display_name=display_name,
                    active=True,
                )
                session.add(membership)
            else:
                membership.workspace_id = workspace.id
                membership.role = role
                membership.display_name = display_name
                membership.active = True

            session.commit()
            return workspace.id, membership.id
    finally:
        engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--email",
        default=os.environ.get("DEMO_USER_EMAIL", "inspector@safai-saathi.example"),
    )
    parser.add_argument(
        "--display-name",
        default=os.environ.get("DEMO_DISPLAY_NAME", "निरीक्षक राजेश शर्मा"),
    )
    parser.add_argument(
        "--workspace-label",
        default=os.environ.get("DEMO_WORKSPACE_LABEL", "गोमती नगर · वार्ड 14"),
    )
    parser.add_argument(
        "--role",
        choices=("inspector", "field"),
        default=os.environ.get("DEMO_ROLE", "inspector"),
    )
    args = parser.parse_args()

    env = _load_env()
    supabase_url = (env.get("SUPABASE_URL") or "").strip()
    secret_key = (env.get("SUPABASE_SECRET_KEY") or "").strip()
    migration_url = (env.get("MIGRATION_DATABASE_URL") or "").strip()
    if not supabase_url or not secret_key or not migration_url:
        raise SystemExit(
            "SUPABASE_URL, SUPABASE_SECRET_KEY, and MIGRATION_DATABASE_URL are required."
        )

    password = (env.get("DEMO_USER_PASSWORD") or "").strip()
    if not password:
        password = getpass.getpass("Demo account password (not echoed): ").strip()
    if len(password) < 8:
        raise SystemExit("Password must be at least 8 characters.")

    user_id = _ensure_supabase_user(supabase_url, secret_key, args.email, password)
    workspace_id, membership_id = _upsert_membership(
        migration_url,
        user_id=user_id,
        workspace_label=args.workspace_label,
        role=args.role,
        display_name=args.display_name,
    )
    print(
        json.dumps(
            {
                "status": "provisioned",
                "user_id": str(user_id),
                "workspace_id": str(workspace_id),
                "membership_id": str(membership_id),
                "role": args.role,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
