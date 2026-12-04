from app.rag.citations import inline_ids, reconcile

VALID = {"F1", "F2", "P4", "M1"}


def test_valid_markers_stay_and_join_the_list():
    text, cited = reconcile("Lucro de R$ 15,6 bi [F2], segundo o release [P4].", ["F2"], VALID)
    assert text == "Lucro de R$ 15,6 bi [F2], segundo o release [P4]."
    assert cited == ["F2", "P4"]  # P4 was only in the text: it must still resolve


def test_invented_markers_are_removed_from_the_text_and_the_list():
    text, cited = reconcile("P/L de 4,13 [M9] e lucro [F1].", ["M9", "F1"], VALID)
    assert text == "P/L de 4,13 e lucro [F1]."
    assert cited == ["F1"]


def test_grouped_markers_are_split_and_filtered():
    text, cited = reconcile("Margem de 15,3% [F1, F2; X3].", [], VALID)
    assert text == "Margem de 15,3% [F1][F2]."
    assert cited == ["F1", "F2"]


def test_listed_ids_keep_working_without_markers():
    text, cited = reconcile("Lucro de R$ 15,6 bi.", ["F1", "P4"], VALID)
    assert text == "Lucro de R$ 15,6 bi."
    assert cited == ["F1", "P4"]


def test_inline_ids_in_order_of_first_appearance():
    assert inline_ids("a [P4] b [F1][P4] c [F2, F1]") == ["P4", "F1", "F2"]
