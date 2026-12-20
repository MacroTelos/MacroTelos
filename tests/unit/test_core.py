from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from macrotelos.core.config import load_settings
from macrotelos.core.errors import ConfigError
from macrotelos.core.periods import cutoff, end_of_day, month_end, ordinals, periods_behind
from tests.conftest import ROOT


def test_a_date_means_the_end_of_that_day_in_utc() -> None:
    assert cutoff(date(2005, 3, 31)) == datetime(2005, 3, 31, 23, 59, 59, 999999, tzinfo=UTC)
    assert cutoff(date(2005, 3, 31)) == end_of_day(month_end(2005, 3))


def test_a_moment_is_converted_to_utc_and_needs_a_time_zone() -> None:
    paris = timezone(timedelta(hours=1))
    assert cutoff(datetime(2005, 3, 31, 0, 30, tzinfo=paris)).date() == date(2005, 3, 30)
    with pytest.raises(ValueError, match="time zone"):
        cutoff(datetime(2005, 3, 31))  # noqa: DTZ001


def test_period_labels_agree_with_pandas() -> None:
    months = pd.period_range("1955-01", "2026-12", freq="M")
    assert (ordinals(pd.Series(months.astype(str)), "M") == months.asi8).all()
    quarters = pd.period_range("1955Q1", "2026Q4", freq="Q")
    labels = pd.Series([f"{q.year}-Q{q.quarter}" for q in quarters])
    assert (ordinals(labels, "Q") == quarters.asi8).all()


@pytest.mark.parametrize("label", ["2005-13", "2005-Q1", "2005", "", "2005-1"])
def test_bad_month_labels_are_refused(label: str) -> None:
    with pytest.raises(ValueError, match="not a valid M period"):
        ordinals(pd.Series([label]), "M")


def test_periods_behind_counts_publication_delay() -> None:
    assert periods_behind(pd.Period("2007-01", "M"), date(2007, 3, 31), "M") == 2
    assert periods_behind(pd.Period("2004Q4", "Q"), date(2005, 3, 31), "Q") == 1


def test_settings_find_the_project_from_a_subfolder(tmp_path: Path) -> None:
    settings = load_settings({}, start=ROOT / "src" / "macrotelos")
    assert settings.root == ROOT
    assert settings.data_dir == ROOT / "data"
    moved = load_settings({"MACROTELOS_DATA_DIR": str(tmp_path)}, start=ROOT)
    assert moved.data_dir == tmp_path
    with pytest.raises(ConfigError, match="Run this from"):
        load_settings({}, start=tmp_path)


@pytest.mark.parametrize(
    "contact", ["me@example.com", "mailto:me@example.com", "https://me@example.com", "https://a b"]
)
def test_contact_must_be_a_web_page_not_a_person(contact: str) -> None:
    with pytest.raises(ConfigError, match="MACROTELOS_CONTACT_URL"):
        load_settings({"MACROTELOS_ROOT": str(ROOT), "MACROTELOS_CONTACT_URL": contact})
