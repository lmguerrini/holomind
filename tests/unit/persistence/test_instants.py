"""``_instant`` parses a domain ``IsoDateOrDatetime`` string into the aware instant the derived
``timestamptz`` column stores: a BCE value has no such instant and maps to ``None`` rather than being
refused (the verbatim string is what the repository's own ``_text`` column persists instead), an
unsupported shape is refused, and a date, a year-month, and a bare year are each widened to midnight UTC
of their own first representable instant."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from holomind.persistence.repositories import _instant


def test_instant_returns_none_for_a_bce_value() -> None:
    assert _instant("-0044-03-15") is None


def test_instant_returns_none_for_year_zero() -> None:
    # Astronomical year numbering: "0000" is 1 BCE, the same as a leading "-" -- and datetime.MINYEAR is
    # 1, so Python cannot even represent it to refuse it cleanly; it widens to None like any other BCE
    # value instead of raising.
    assert _instant("0000") is None


def test_instant_returns_none_for_a_year_month_in_year_zero() -> None:
    assert _instant("0000-01") is None


def test_instant_widens_a_bare_date_to_midnight_utc() -> None:
    assert _instant("2026-05-01") == datetime(2026, 5, 1, 0, 0, 0, tzinfo=UTC)


def test_instant_widens_a_year_month_to_the_first_of_the_month_at_midnight_utc() -> None:
    assert _instant("2026-05") == datetime(2026, 5, 1, 0, 0, 0, tzinfo=UTC)


def test_instant_widens_a_bare_year_to_january_first_at_midnight_utc() -> None:
    assert _instant("2026") == datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)


def test_instant_refuses_an_unsupported_shape() -> None:
    with pytest.raises(ValueError, match="not a supported iso date or datetime"):
        _instant("203")
