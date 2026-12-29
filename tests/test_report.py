from bench.report import METHODS, score, together


def row(person, received, truth, due, *, verdict, paid, ambiguous=False, clear=True):
    return {
        "person": person, "received": received, "via": "direct",
        "truth": {"changed": truth, "due": due, "ambiguous": ambiguous},
        "amends": {"verdict": verdict, "due": paid, "clear": clear},
        "rerun_once": {"changed": paid != received, "due": paid},
    }  # fmt: skip


def test_each_kind_of_result_is_counted_once():
    rows = [
        row("a", 0, True, 100, verdict="changed", paid=100),  # right
        row("b", 0, True, 100, verdict="changed", paid=300),  # found, but the amount is $2 too high
        row("c", 0, True, 100, verdict="unstable", paid=0),  # a person decides, so no money moves
        row("d", 0, True, 100, verdict="unaffected", paid=0),  # missed: $1 is not paid
        row("e", 0, False, 0, verdict="changed", paid=50),  # paid for nothing
        row("g", 0, False, 0, verdict="unstable", paid=0),  # a person looks at it for nothing
        row("f", 0, True, 900, verdict="unaffected", paid=0, ambiguous=True),  # no single truth: counts nowhere
    ]
    out = score(rows, "amends", money=True)
    assert (out["found"], out["to_person"], out["missed"], out["wrong"], out["needless"]) == (2, 1, 1, 1, 1)
    assert (out["money_wrong"], out["people_paid_wrong"], out["people_held"]) == (200 + 100 + 50, 3, 2)
    # A method that never asks a person also answers for the person that Amends handed over.
    assert score(rows, "rerun_once", money=True)["money_wrong"] == 200 + 100 + 100 + 50


def test_money_is_never_taken_back():
    rows = [
        row("a", 500, True, 200, verdict="changed", paid=200),
        row("b", 500, True, 200, verdict="unaffected", paid=500),
    ]
    assert score(rows, "amends", money=True)["money_wrong"] == 0


def test_the_sum_over_corrections_adds_up():
    def one(money):
        m = {"found": 3, "missed": 1, "to_person": 1, "wrong": 2, "needless": 4, "knock_on_found": 0}
        paid = {"money_wrong": 500, "people_paid_wrong": 2, "people_held": 1} if money else {}
        methods = [{"key": k, "name": n, **m, **(paid if k == "amends" else {})} for k, n in METHODS.items()]
        return {
            "people": 10,
            "decisions": 12,
            "set_aside": 1,
            "changed": 5,
            "knock_on": 0,
            "truth_answers": 10,
            "methods": methods,
        }

    out = together([one(True), one(True), one(False)])
    amends, *_, window = out["methods"]
    assert (out["title"], out["decisions"], out["changed"]) == ("All 3 together", 36, 15)
    assert (amends["found"], amends["wrong"], amends["money_wrong"], amends["people_held"]) == (9, 6, 1000, 2)
    assert window["found"] == 9 and "money_wrong" not in window
