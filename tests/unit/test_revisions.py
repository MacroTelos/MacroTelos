import pandas as pd
import pytest

from macrotelos.data.revisions import first_and_latest, summarise


def quarterly(start: str, *levels: float) -> pd.Series:
    return pd.Series(levels, index=pd.period_range(start, periods=len(levels), freq="Q"))


def test_revisions_worked_out_by_hand() -> None:
    """Q2 is first reported as +2% then +1%. Q3 is first reported as +1% then -1%."""
    vintages = [
        quarterly("2005Q1", 100.0, 102.0),
        quarterly("2005Q1", 100.0, 102.0, 103.02),
        quarterly("2005Q1", 100.0, 101.0, 99.99),
    ]
    table = first_and_latest(vintages, "level")
    assert table["first"].round(6).tolist() == [2.0, 1.0]
    assert table["latest"].round(6).tolist() == [1.0, -1.0]
    result = summarise(table, "2005Q2", "2005Q3")
    assert (result.periods, result.sign_changes) == (2, 1)
    assert result.mean_first == pytest.approx(1.5)
    assert result.mean_absolute_revision == pytest.approx(1.5)
    assert result.largest_revision == pytest.approx(2.0)


def test_a_new_base_year_or_unit_is_not_a_revision() -> None:
    levels = quarterly("2005Q1", 100.0, 102.0, 103.0)
    table = first_and_latest([levels, levels * 0.25, levels * 1.1], "level")
    assert table["revision"].abs().max() < 1e-12


def test_a_short_edition_does_not_erase_first_estimates() -> None:
    full = quarterly("2005Q1", 100.0, 102.0, 103.0, 104.0)
    table = first_and_latest([full, full.iloc[2:], full], "level")
    assert len(table) == 3


def test_an_empty_range_is_an_error() -> None:
    table = first_and_latest([quarterly("2005Q1", 100.0, 102.0)], "level")
    with pytest.raises(ValueError, match="no estimates"):
        summarise(table, "2010Q1", "2010Q4")
