from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from ..config import settings
from ..dependencies import COOKIE, DB, CurrentUser, limiter
from ..models import Membership, User, Workspace
from ..schemas import Credentials, Profile, Registration

router = APIRouter(prefix="/auth", tags=["auth"])
hasher = PasswordHasher()
dummy_hash = hasher.hash("timing placeholder")


def start_session(user: User, response: Response):
    lifetime = timedelta(minutes=settings.session_minutes)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "exp": datetime.now(UTC) + lifetime,
            "ver": user.session_version,
        },
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    return user


@router.post("/register", response_model=Profile, status_code=201)
@limiter.limit("10/minute")
def register(request: Request, response: Response, data: Registration, db: DB):
    user = User(
        name=data.name,
        email=data.email.lower(),
        password_hash=hasher.hash(data.password.get_secret_value()),
    )
    try:
        with db.begin():
            db.add(user)
            db.flush()
            workspace = Workspace(name="Personal workspace", owner_id=user.id)
            db.add(workspace)
            db.flush()
            db.add(Membership(user_id=user.id, workspace_id=workspace.id, role="owner"))
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(409, "This email is already registered.") from None
        raise
    return start_session(user, response)


@router.post("/login", response_model=Profile)
@limiter.limit("15/minute")
def login(request: Request, response: Response, data: Credentials, db: DB):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    try:
        hasher.verify(
            user.password_hash if user else dummy_hash, data.password.get_secret_value()
        )
    except VerifyMismatchError:
        user = None
    if not user:
        raise HTTPException(401, "Incorrect email or password.")
    return start_session(user, response)


@router.get("/me", response_model=Profile)
def profile(user: CurrentUser):
    return user


@router.post("/logout", status_code=204)
def logout(response: Response, user: CurrentUser, db: DB):
    db.execute(
        update(User)
        .where(User.id == user.id)
        .values(session_version=User.session_version + 1)
    )
    db.commit()
    response.delete_cookie(COOKIE, secure=settings.cookie_secure, httponly=True)
