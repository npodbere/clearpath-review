"""The sign-in endpoints: the picker list, picking a person, /me and the demo reset."""

import jwt
import pytest

from app.auth import ALGORITHM, create_token
from app.config import get_settings
from app.models import Membership, Role, User
from app.seed import seed


@pytest.fixture
def seeded(session):
    seed(session, with_history=False)
    return session


def person(session, name: str) -> User:
    return session.query(User).filter_by(name=name).one()


def member(session, name: str, role: Role, affiliate: str | None = None) -> Membership:
    for m in person(session, name).memberships:
        if m.role == role and (m.affiliate.name if m.affiliate else None) == affiliate:
            return m
    raise LookupError(name)


def sign_in(client, user: User) -> str:
    return client.post("/api/session", json={"user_id": user.id}).json()["token"]


def auth(token: str, membership_id: int | None = None) -> dict:
    h = {"Authorization": f"Bearer {token}"}
    if membership_id is not None:
        h["X-Membership-Id"] = str(membership_id)
    return h


def test_picker_list_is_open_and_has_every_role(client, seeded):
    entries = client.get("/api/memberships").json()
    assert len(entries) == 9
    assert all(e["description"] for e in entries)
    jordan = [e for e in entries if e["name"] == "Jordan Lee"]
    assert {e["role"] for e in jordan} == {"marketer", "reviewer"}
    assert all("can't review their own work" in e["description"] for e in jordan)


def test_open_endpoints_never_return_emails(client, seeded):
    assert "@" not in client.get("/api/memberships").text
    assert "@" not in client.post("/api/session", json={"user_id": person(seeded, "Maya Chen").id}).text


def test_session_returns_a_token_for_the_person(client, seeded):
    maya = person(seeded, "Maya Chen")
    body = client.post("/api/session", json={"user_id": maya.id}).json()
    assert jwt.decode(body["token"], get_settings().jwt_secret, algorithms=[ALGORITHM])["sub"] == str(maya.id)
    assert body["user"] == {"id": maya.id, "name": "Maya Chen"}


def test_session_for_unknown_person_is_404(client, seeded):
    response = client.post("/api/session", json={"user_id": 999})
    assert response.status_code == 404
    assert response.json()["code"] == "person_not_found"


def test_me_without_a_role_lists_all_my_roles(client, seeded):
    jordan = person(seeded, "Jordan Lee")
    body = client.get("/api/me", headers=auth(sign_in(client, jordan))).json()
    assert {m["role"] for m in body["memberships"]} == {"marketer", "reviewer"}
    assert body["acting_as"] is None


def test_me_with_a_role_says_which_is_active(client, seeded):
    sam = person(seeded, "Sam Ortiz")
    rate_scout = member(seeded, "Sam Ortiz", Role.AFFILIATE, "RateScout")
    body = client.get("/api/me", headers=auth(sign_in(client, sam), rate_scout.id)).json()
    assert body["acting_as"]["affiliate"]["name"] == "RateScout"


def test_me_refuses_someone_elses_role(client, seeded):
    maya = person(seeded, "Maya Chen")
    response = client.get("/api/me", headers=auth(sign_in(client, maya), member(seeded, "Priya Shah", Role.MARKETER).id))
    assert response.status_code == 403


def test_reset_needs_a_session(client, seeded):
    assert client.post("/api/demo/reset").status_code == 401


def test_reset_restores_the_sample_data_and_keeps_the_session(client, seeded):
    maya = member(seeded, "Maya Chen", Role.REVIEWER)
    token = sign_in(client, maya.user)
    seeded.add(User(name="Temporary", email="temp@clearpath.example"))
    seeded.commit()
    assert client.post("/api/demo/reset", headers=auth(token, maya.id)).json() == {"ok": True}
    assert seeded.query(User).count() == 7
    me = client.get("/api/me", headers=auth(token, maya.id))
    assert me.status_code == 200
    body = me.json()
    # Ids are reseeded in the same order, so the token and role still point at Maya.
    assert body["user"] == {"id": maya.user_id, "name": "Maya Chen"}
    assert body["acting_as"]["membership_id"] == maya.id
    assert body["acting_as"]["user_id"] == maya.user_id
    assert body["acting_as"]["role"] == "reviewer"


# --- demo mode off (a real deployment, where SSO issues tokens) -------------------------------


@pytest.fixture
def demo_off(client):
    from app.main import app

    app.dependency_overrides[get_settings] = lambda: get_settings().model_copy(update={"demo_mode": False})
    yield client
    app.dependency_overrides.pop(get_settings, None)


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [("get", "/api/memberships", None), ("post", "/api/session", {"user_id": 1}), ("post", "/api/demo/reset", None)],
)
def test_demo_endpoints_dont_exist_without_demo_mode(demo_off, seeded, method, path, body):
    response = getattr(demo_off, method)(path, **({"json": body} if body else {}))
    assert response.status_code == 404
    assert response.json()["code"] == "demo_disabled"


def test_tokens_still_work_without_demo_mode(demo_off, seeded):
    """The token path stays: only how a token is issued changes (SSO instead of the picker)."""
    maya = member(seeded, "Maya Chen", Role.REVIEWER)
    token, _ = create_token(maya.user_id, get_settings())
    assert demo_off.get("/api/me", headers=auth(token, maya.id)).json()["user"]["name"] == "Maya Chen"
