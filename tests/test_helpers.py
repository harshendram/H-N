import pytest

from amends.agents.helpers import NoMatch, Rejected, checked_letter, checked_scope, fill_letter

SOURCES = [{"id": "policy/a", "version": 1, "body": "Pay after 4 hours. Refuse after 4 days."}]
GOOD = {"subject": "We made a mistake", "body": "Dear {name}, we owe you {amount} for {claims}."}


def scope(**kw):
    base = {"reason": "", "source_id": "policy/a", "version": 1, "find": "after 4 hours", "replace": "after 3 hours"}
    return checked_scope({**base, **kw}, SOURCES)


def test_an_exact_edit_is_accepted():
    assert scope()["body"] == "Pay after 3 hours. Refuse after 4 days."


@pytest.mark.parametrize(
    "bad", [{"find": "after 4"}, {"find": "after 9 hours"}, {"find": ""}, {"replace": "after 4 hours"}]
)
def test_an_edit_that_does_not_fit_is_refused(bad):
    with pytest.raises(Rejected):
        scope(**bad)


def test_no_match_is_a_normal_answer():
    with pytest.raises(NoMatch):
        scope(source_id="none")


@pytest.mark.parametrize(
    "body",
    [
        "Dear {name}, we owe you {amount}.",  # a placeholder is missing
        "Dear {name}, we owe you {amount} for {claims}. That is $500.",  # the agent invented an amount
        "Dear {name}, {name}, we owe you {amount} for {claims}.",
        "Dear {name}, we owe you {amount} for {claims}. {secret}",
    ],
)
def test_letters_with_invented_parts_are_refused(body):
    with pytest.raises(Rejected):
        checked_letter({**GOOD, "body": body})


def test_code_fills_in_the_amount():
    checked_letter(GOOD)
    letter = fill_letter(GOOD, name="Amara {claims} Bilal", cents=30400, claims=["c111", "c409"])
    assert letter["body"] == "Dear Amara {claims} Bilal, we owe you $304.00 for c111, c409."
