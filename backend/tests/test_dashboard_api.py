"""What the dashboard needs from the API: the "updated since you reviewed" filter (same query
as the list and counts)."""

import pytest

from tests.people import PRIYA_EMAIL, alex, maya, priya
from tests.test_queue import counts, ids
from tests.test_review import decide_flag, flags_of
from tests.test_versions import V1, new_version


# --- updated since you reviewed ----------------------------------------------------------------


@pytest.fixture
def updated(client, seeded):
    """Maya decided on Priya's v1; Priya then saved v2."""
    decide_flag(client, maya(seeded), flags_of(seeded, PRIYA_EMAIL)[0].id, "accept")
    new_version(client, priya(seeded), PRIYA_EMAIL, V1 + " Offer ends Dec 31.")
    return seeded


def test_updated_filter_lists_what_changed_since_you_reviewed(client, updated):
    assert ids(client, maya(updated), updated=True) == [PRIYA_EMAIL]
    assert counts(client, maya(updated), updated=True) == {"needs_review": 1, "waiting": 0, "done": 0}


def test_updated_filter_is_per_reviewer(client, updated):
    assert ids(client, alex(updated), updated=True) == []  # Alex never reviewed it
    assert ids(client, priya(updated), updated=True) == []  # only reviewers have a "last reviewed"


def test_updated_clears_once_you_act_on_the_new_version(client, updated):
    v2_flag = flags_of(updated, PRIYA_EMAIL)[0]
    decide_flag(client, maya(updated), v2_flag.id, "dismiss", "Footnote", version=2)
    assert ids(client, maya(updated), updated=True) == []
