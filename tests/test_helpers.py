import pytest

from amends.agents.helpers import Rejected, checked_edit, checked_letter, checked_quote, fill_letter

SOURCE = {"kind": "policy", "body": "Pay after 4 hours. Refuse after 4 days."}
GOOD = {"subject": "We made a mistake", "body": "Dear {name}, we owe you {amount} for {claims}."}


def edit(find="after 4 hours", replace="after 3 hours", source=SOURCE):
    return checked_edit({"find": find, "replace": replace}, source, ("policy",), 100)


def test_an_exact_edit_is_accepted():
    assert edit() == "Pay after 3 hours. Refuse after 4 days."


@pytest.mark.parametrize(
    "bad",
    [
        {"find": "after 4"}, {"find": "after 9 hours"}, {"find": ""}, {"replace": "after 4 hours"},
        {"replace": "x" * 200}, {"source": None}, {"source": {**SOURCE, "kind": "message"}},
    ],
)  # fmt: skip
def test_an_edit_that_does_not_fit_is_refused(bad):
    with pytest.raises(Rejected):
        edit(**bad)


def test_a_reason_must_be_quoted_word_for_word():
    checked_quote("“Pay  after 4 HOURS”", SOURCE["body"])
    for quote, text in (("Pay after 5 hours", SOURCE["body"]), ("Pay", SOURCE["body"]), ("anything", None)):
        with pytest.raises(Rejected):
            checked_quote(quote, text)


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
