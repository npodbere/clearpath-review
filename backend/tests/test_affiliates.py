"""The partner list for the queue's filter: only partners this role may see."""

from app.models import Role
from tests.people import as_, maya, priya, sam_lendfinder


def names(client, headers) -> list[str]:
    response = client.get("/api/affiliates", headers=headers)
    assert response.status_code == 200, response.text
    return [a["name"] for a in response.json()]


def test_reviewers_see_every_partner(client, seeded):
    assert names(client, maya(seeded)) == ["CardCompare", "HomeQualify", "LendFinder", "RateScout"]


def test_an_affiliate_sees_only_the_partner_of_the_role_used(client, seeded):
    assert names(client, sam_lendfinder(seeded)) == ["LendFinder"]
    assert names(client, as_(seeded, "Sam Ortiz", Role.AFFILIATE, "RateScout")) == ["RateScout"]


def test_marketers_see_no_partners(client, seeded):
    assert names(client, priya(seeded)) == []


def test_partners_need_a_session(client, seeded):
    assert client.get("/api/affiliates").status_code == 401
