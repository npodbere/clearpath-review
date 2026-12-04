"""Who is asking: tokens, the role header, and the errors each failure gives.

These run against a tiny test-only app, so they check the actor logic on its own; the real
endpoints are tested in test_session_routes.py."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth import ALGORITHM, Actor, create_token, get_actor, get_current_user, require_role
from app.config import Settings, get_settings
from app.db import get_session
from app.errors import register_error_handlers
from app.models import Membership, Role, User
from app.seed import seed


@pytest.fixture
def seeded(session):
    seed(session, with_history=False)
    return session


@pytest.fixture
def api(seeded):
    app = FastAPI()
    register_error_handlers(app)
    app.dependency_overrides[get_session] = lambda: seeded

    @app.get("/person")
    def person(user: User = Depends(get_current_user)) -> dict:
        return {"name": user.name}

    @app.get("/actor")
    def actor(a: Actor = Depends(get_actor)) -> dict:
        return {"name": a.user_name, "role": a.role.value, "affiliate_id": a.affiliate_id}

    @app.get("/reviewers-only")
    def reviewers_only(a: Actor = Depends(require_role(Role.REVIEWER))) -> dict:
        return {"role": a.role.value}

    return TestClient(app)


def membership(session, name: str, role: Role, affiliate: str | None = None) -> Membership:
    for m in session.query(Membership).join(User).filter(User.name == name, Membership.role == role):
        if (m.affiliate.name if m.affiliate else None) == affiliate:
            return m
    raise LookupError(name)


def token_for(m: Membership) -> str:
    return create_token(m.user_id, get_settings())[0]


def headers(token: str, membership_id: int | None = None) -> dict:
    h = {"Authorization": f"Bearer {token}"}
    if membership_id is not None:
        h["X-Membership-Id"] = str(membership_id)
    return h


def assert_error(response, status: int, code: str):
    assert response.status_code == status, response.text
    assert response.json()["code"] == code
    if status == 401:
        assert response.headers["WWW-Authenticate"] == "Bearer"


# --- the token -------------------------------------------------------------------------------


def test_token_holds_only_the_person_and_times(seeded):
    m = membership(seeded, "Maya Chen", Role.REVIEWER)
    claims = jwt.decode(token_for(m), get_settings().jwt_secret, algorithms=[ALGORITHM])
    assert set(claims) == {"sub", "iat", "exp"}
    assert claims["sub"] == str(m.user_id)


def test_valid_token_identifies_the_person(api, seeded):
    m = membership(seeded, "Maya Chen", Role.REVIEWER)
    assert api.get("/person", headers=headers(token_for(m))).json() == {"name": "Maya Chen"}


@pytest.mark.parametrize("auth", [None, "", "Bearer", "Bearer   ", "Basic abc", "Token abc"])
def test_missing_or_malformed_authorization_is_401(api, auth):
    h = {} if auth is None else {"Authorization": auth}
    assert_error(api.get("/person", headers=h), 401, "sign_in_required")


def test_tampered_token_is_401(api, seeded):
    maya = membership(seeded, "Maya Chen", Role.REVIEWER)
    alex = membership(seeded, "Alex Rivera", Role.REVIEWER)
    header, _, signature = token_for(maya).split(".")
    forged = jwt.encode({"sub": str(alex.user_id), "iat": 0, "exp": 9999999999}, "x", algorithm=ALGORITHM).split(".")[1]
    assert_error(api.get("/person", headers=headers(f"{header}.{forged}.{signature}")), 401, "invalid_session")


def test_token_signed_with_another_secret_is_401(api):
    token, _ = create_token(1, Settings(jwt_secret="someone-elses-secret-that-is-long-enough"))
    assert_error(api.get("/person", headers=headers(token)), 401, "invalid_session")


def test_alg_none_token_is_401(api):
    unsigned = jwt.encode({"sub": "1", "iat": 0, "exp": 9999999999}, key=None, algorithm="none")
    assert_error(api.get("/person", headers=headers(unsigned)), 401, "invalid_session")


def test_expired_token_is_401_with_its_own_code(api):
    token, _ = create_token(1, get_settings(), now=datetime.now(UTC) - timedelta(hours=9))
    assert_error(api.get("/person", headers=headers(token)), 401, "session_expired")


def test_token_for_a_person_who_no_longer_exists_is_401(api):
    token, _ = create_token(999, get_settings())
    assert_error(api.get("/person", headers=headers(token)), 401, "invalid_session")


# --- the role header -------------------------------------------------------------------------


def test_actor_needs_a_role(api, seeded):
    m = membership(seeded, "Maya Chen", Role.REVIEWER)
    assert_error(api.get("/actor", headers=headers(token_for(m))), 422, "role_required")


@pytest.mark.parametrize("value", ["", "abc", "1.5"])
def test_malformed_role_header_is_422(api, seeded, value):
    m = membership(seeded, "Maya Chen", Role.REVIEWER)
    assert_error(api.get("/actor", headers=headers(token_for(m)) | {"X-Membership-Id": value}), 422, "role_required")


def test_someone_elses_role_is_403(api, seeded):
    maya = membership(seeded, "Maya Chen", Role.REVIEWER)
    sams = membership(seeded, "Sam Ortiz", Role.AFFILIATE, "LendFinder")
    assert_error(api.get("/actor", headers=headers(token_for(maya), sams.id)), 403, "role_not_yours")


def test_role_that_doesnt_exist_gets_the_same_403(api, seeded):
    maya = membership(seeded, "Maya Chen", Role.REVIEWER)
    assert_error(api.get("/actor", headers=headers(token_for(maya), 999)), 403, "role_not_yours")


def test_a_removed_role_stops_working_on_the_next_request(api, seeded):
    m = membership(seeded, "Maya Chen", Role.REVIEWER)
    token, membership_id = token_for(m), m.id
    assert api.get("/actor", headers=headers(token, membership_id)).status_code == 200

    seeded.delete(m)
    seeded.commit()

    # Same token, same header: the role is checked against the database on every request.
    assert_error(api.get("/actor", headers=headers(token, membership_id)), 403, "role_not_yours")


def test_a_changed_role_takes_effect_on_the_next_request(api, seeded, test_engine):
    m = membership(seeded, "Priya Shah", Role.MARKETER)
    token, membership_id = token_for(m), m.id
    assert_error(api.get("/reviewers-only", headers=headers(token, membership_id)), 403, "wrong_role")

    # The requests share `seeded`: forget what it loaded, then change the role from a separate
    # session, so the next request can only see the change by reading the database.
    seeded.expunge_all()
    with Session(test_engine) as other:
        other.get(Membership, membership_id).role = Role.REVIEWER
        other.commit()

    assert api.get("/actor", headers=headers(token, membership_id)).json()["role"] == "reviewer"
    assert api.get("/reviewers-only", headers=headers(token, membership_id)).status_code == 200


def test_one_token_works_for_both_of_jordans_roles(api, seeded):
    token = token_for(membership(seeded, "Jordan Lee", Role.MARKETER))
    for role in (Role.MARKETER, Role.REVIEWER):
        m = membership(seeded, "Jordan Lee", role)
        assert api.get("/actor", headers=headers(token, m.id)).json()["role"] == role.value


def test_affiliate_role_carries_its_partner(api, seeded):
    for partner in ("LendFinder", "RateScout"):
        m = membership(seeded, "Sam Ortiz", Role.AFFILIATE, partner)
        assert api.get("/actor", headers=headers(token_for(m), m.id)).json()["affiliate_id"] == m.affiliate_id


def test_internal_roles_have_no_partner(api, seeded):
    m = membership(seeded, "Priya Shah", Role.MARKETER)
    assert api.get("/actor", headers=headers(token_for(m), m.id)).json()["affiliate_id"] is None


# --- require_role ----------------------------------------------------------------------------


def test_require_role_allows_the_right_role(api, seeded):
    m = membership(seeded, "Maya Chen", Role.REVIEWER)
    assert api.get("/reviewers-only", headers=headers(token_for(m), m.id)).json() == {"role": "reviewer"}


def test_require_role_refuses_other_roles(api, seeded):
    m = membership(seeded, "Jordan Lee", Role.MARKETER)
    assert_error(api.get("/reviewers-only", headers=headers(token_for(m), m.id)), 403, "wrong_role")
