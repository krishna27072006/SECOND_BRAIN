from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from ..dependencies import DB, CurrentUser
from ..models import Membership, Workspace
from ..schemas import WorkspaceView

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def owned_by(user_id: UUID):
    return (
        select(Workspace)
        .join(Membership)
        .where(
            Workspace.owner_id == user_id,
            Membership.user_id == user_id,
            Membership.role == "owner",
        )
    )


@router.get("", response_model=list[WorkspaceView])
def workspaces(user: CurrentUser, db: DB):
    return db.scalars(owned_by(user.id)).all()


@router.get("/{workspace_id}", response_model=WorkspaceView)
def workspace(workspace_id: UUID, user: CurrentUser, db: DB):
    result = db.scalar(owned_by(user.id).where(Workspace.id == workspace_id))
    if not result:
        raise HTTPException(404, "Workspace not found.")
    return result
