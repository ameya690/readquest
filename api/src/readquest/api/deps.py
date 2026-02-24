from __future__ import annotations

import uuid
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from readquest.db.models import Child, Guardian, ReadingSession
from readquest.db.session import get_db
from readquest.security import decode_token

DB = Annotated[AsyncSession, Depends(get_db)]
_bearer = HTTPBearer(auto_error=False)


async def current_guardian(
    db: DB, creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> Guardian:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    try:
        gid = decode_token(creds.credentials)
    except (jwt.PyJWTError, ValueError, KeyError) as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid token") from e
    guardian = await db.get(Guardian, gid)
    if guardian is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown account")
    return guardian


CurrentGuardian = Annotated[Guardian, Depends(current_guardian)]


async def owned_child(db: AsyncSession, guardian: Guardian, child_id: uuid.UUID) -> Child:
    child = await db.scalar(
        select(Child).where(Child.id == child_id, Child.guardian_id == guardian.id)
    )
    if child is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "child not found")
    return child


async def owned_session(
    db: AsyncSession, guardian: Guardian, session_id: uuid.UUID
) -> tuple[ReadingSession, Child]:
    row = (
        await db.execute(
            select(ReadingSession, Child)
            .join(Child, Child.id == ReadingSession.child_id)
            .where(ReadingSession.id == session_id, Child.guardian_id == guardian.id)
        )
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "session not found")
    return row[0], row[1]
