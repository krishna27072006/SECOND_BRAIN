from contextlib import contextmanager
from uuid import UUID, uuid4

import jwt

from app.config import settings
from app.database import get_db
from app.dependencies import COOKIE
from app.main import app
from app.models import User

AUTH = "/api/v1/auth"
WORK = "/api/v1/workspaces"


def account():
    return {
        "name": " Ada ",
        "email": f"{uuid4()}@example.com",
        "password": str(uuid4()),
    }


def test_registration_and_isolation(client):
    first = account()
    result = client.post(AUTH + "/register", json=first)
    assert result.status_code == 201, result.text
    assert set(result.json()) == {"name", "email", "id"}
    assert result.json()["name"] == "Ada"
    assert "HttpOnly" in result.headers["set-cookie"]
    assert "samesite=lax" in result.headers["set-cookie"].lower()
    with contextmanager(app.dependency_overrides[get_db])() as db:
        saved = db.get(User, UUID(result.json()["id"]))
        assert saved.password_hash.startswith("$argon2id$")
    assert (
        client.post(
            AUTH + "/register", json={**first, "email": first["email"].upper()}
        ).status_code
        == 409
    )
    [space] = client.get(WORK).json()
    assert space["personal"]
    path = WORK + "/" + space["id"]
    assert client.get(path).json() == space
    assert client.post(AUTH + "/register", json=account()).status_code == 201
    assert space not in client.get(WORK).json()
    assert client.get(path).status_code == 404


def test_sessions(client):
    data = account()
    assert client.get(WORK).status_code == 401
    assert client.post(AUTH + "/register", json=data).status_code == 201
    old = client.cookies[COOKIE]
    assert client.post(AUTH + "/logout").status_code == 204
    assert COOKIE not in client.cookies
    client.cookies.set(COOKIE, old)
    assert client.get(AUTH + "/me").status_code == 401
    client.cookies.clear()
    del data["name"]
    assert (
        client.post(
            AUTH + "/login", json={**data, "password": str(uuid4())}
        ).status_code
        == 401
    )
    assert client.post(AUTH + "/login", json=data).status_code == 200
    assert client.get(AUTH + "/me").json()["email"] == data["email"]
    key = settings.jwt_secret.get_secret_value()
    claims = jwt.decode(client.cookies[COOKIE], key, algorithms=["HS256"])
    client.cookies.clear()
    client.cookies.set(COOKIE, jwt.encode({**claims, "exp": 1}, key, algorithm="HS256"))
    assert client.get(WORK).status_code == 401
    client.cookies.set(COOKIE, "broken")
    assert client.get(WORK).status_code == 401


def test_validation_and_csrf(client):
    data = account()
    assert (
        client.post(
            AUTH + "/register",
            json=data,
            headers={"origin": "https://untrusted.example"},
        ).status_code
        == 403
    )
    result = client.post(AUTH + "/register", json={**data, "name": " "})
    assert result.status_code == 422 and data["password"] not in result.text
    assert (
        client.post(AUTH + "/register", json={**data, "password": "short"}).status_code
        == 422
    )
    del client.headers["origin"]
    assert client.post(AUTH + "/logout").status_code == 403


def test_rate_limit(client):
    data = account()
    del data["name"]
    for _ in range(15):
        assert client.post(AUTH + "/login", json=data).status_code == 401
    assert client.post(AUTH + "/login", json=data).status_code == 429
