from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.financials import build_periods, parse_companyfacts

STAMP = datetime(2025, 3, 1, 12, 0, 0, tzinfo=timezone.utc)


def _facts(payload: dict[str, Any]) -> list[dict[str, Any]]:
    availability = {"0000000000-25-000001": (STAMP, "acceptance")}
    return parse_companyfacts(payload, availability)


def _payload(tags: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    return {
        "facts": {
            "us-gaap": {
                name: {"units": {"USD": entries}} for name, entries in tags.items()
            }
        }
    }


def _entry(**extra: Any) -> dict[str, Any]:
    row = {
        "accn": "0000000000-25-000001",
        "form": "10-K",
        "filed": "2025-03-01",
        "fy": 2025,
        "fp": "FY",
    }
    row.update(extra)
    return row


def _duration(val: float) -> list[dict[str, Any]]:
    """Un chiffre de flux sur 12 mois, pour creer une periode annuelle."""
    return [_entry(start="2024-02-01", end="2025-01-31", val=val)]


def test_total_liabilities_is_computed_when_sec_does_not_tag_it() -> None:
    raw = _payload(
        {
            "Revenues": _duration(2000),
            "Assets": [_entry(end="2025-01-31", val=1000)],
            "StockholdersEquity": [_entry(end="2025-01-31", val=400)],
        }
    )
    periods = build_periods(_facts(raw), horizon="annual", limit=5)
    assert periods[0]["values"]["liabilities"]["value"] == 600
    assert periods[0]["values"]["liabilities"]["computed"] is True


def test_ratio_takes_the_later_publication_time() -> None:
    revenue_stamp = datetime(2025, 3, 1, 12, 0, 0, tzinfo=timezone.utc)
    profit_stamp = datetime(2025, 5, 1, 9, 30, 0, tzinfo=timezone.utc)
    availability = {
        "0000000000-25-000001": (revenue_stamp, "acceptance"),
        "0000000000-25-000002": (profit_stamp, "acceptance"),
    }
    raw = _payload(
        {
            "Revenues": _duration(2000),
            "GrossProfit": [
                _entry(
                    start="2024-02-01",
                    end="2025-01-31",
                    val=1000,
                    accn="0000000000-25-000002",
                    form="10-K/A",
                )
            ],
        }
    )
    periods = build_periods(parse_companyfacts(raw, availability), horizon="annual", limit=5)
    margin = periods[0]["values"]["gross_margin"]
    assert round(margin["value"], 5) == 50
    assert margin["available_at"] == profit_stamp
    assert margin["accession_number"] == "0000000000-25-000002"
    assert margin["computed"] is True


def test_tagged_liabilities_win_over_the_computed_one() -> None:
    raw = _payload(
        {
            "Revenues": _duration(2000),
            "Assets": [_entry(end="2025-01-31", val=1000)],
            "StockholdersEquity": [_entry(end="2025-01-31", val=400)],
            "Liabilities": [_entry(end="2025-01-31", val=590)],
        }
    )
    periods = build_periods(_facts(raw), horizon="annual", limit=5)
    assert periods[0]["values"]["liabilities"]["value"] == 590
    assert periods[0]["values"]["liabilities"]["computed"] is False
