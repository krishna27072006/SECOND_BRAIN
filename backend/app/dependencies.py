from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import User

DB = Annotated[Session, Depends(get_db)]
limiter = Limiter(key_func=get_remote_address)
COOKIE = "sb_session"


def current_user(request: Request, db: DB):
    denied = HTTPException(401, "Please sign in again.")
    try:
        claims = jwt.decode(
            request.cookies.get(COOKIE, ""),
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "ver"]},
        )
        user_id = UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise denied from None
    user = db.get(User, user_id)
    if not user or user.session_version != claims["ver"]:
        raise denied
    return user


CurrentUser = Annotated[User, Depends(current_user)]
