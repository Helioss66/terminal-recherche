from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from app import config
from app.sec import SecClient, SecError, parse_company, parse_filings

FIXTURE = Path(__file__).parent / "fixtures" / "submissions_test.json"


@pytest.fixture()
def raw() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_parse_company_keeps_edgar_fields(raw: dict) -> None:
    company = parse_company(raw)
    assert company["cik"] == "0001045810"
    assert company["ticker"] == "NVDA"
    assert company["name"] == "NVIDIA CORP"
    assert company["sic_description"] == "Semiconductors & Related Devices"
    assert company["exchanges"] == "Nasdaq"
    assert company["former_names"] == "NVIDIA CORP/CA"
    assert company["business_city"] == "Santa Clara"


def test_parse_filings_sorted_by_available_at(raw: dict) -> None:
    filings = parse_filings(raw)
    assert len(filings) == 7
    stamps = [f["available_at"] for f in filings]
    assert stamps == sorted(stamps, reverse=True)
    assert filings[0]["accession_number"] == "0001045810-26-000002"
    assert filings[0]["form"] == "8-K"
    assert filings[0]["available_at_source"] == "acceptance"
    assert filings[0]["url"] == (
        "https://www.sec.gov/Archives/edgar/data/1045810/"
        "000104581026000002/nvda-8k_20260108.htm"
    )
    assert filings[0]["index_url"].endswith("0001045810-26-000002-index.htm")


def test_missing_acceptance_time_falls_back_to_filing_date(raw: dict) -> None:
    filings = parse_filings(raw)
    late = next(f for f in filings if f["accession_number"] == "0001045810-25-000009")
    assert late["available_at_source"] == "filing_date_fallback"
    assert late["available_at"].isoformat().startswith("2025-09-15T23:59:59")


def test_fallback_is_marked_as_estimate(raw: dict) -> None:
    recent = raw["filings"]["recent"]
    recent["acceptanceDateTime"][0] = ""
    filings = parse_filings(raw)
    ten_k = next(f for f in filings if f["accession_number"] == "0001045810-25-000042")
    assert ten_k["available_at_source"] == "filing_date_fallback"
    assert ten_k["available_at"].isoformat().startswith("2025-02-26T23:59:59")


def test_sec_refusal_raises_readable_error(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="forbidden")

    client = SecClient(
        "test-agent (test@example.com)",
        data_dir=tmp_path,
        min_interval=0,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(SecError) as excinfo:
        client.submissions("0001045810")
    assert "SEC_CONTACT_EMAIL" in str(excinfo.value)
    client.close()


def test_ticker_map_reads_sec_file(tmp_path: Path) -> None:
    payload = {
        "0": {"cik_str": 1045810, "ticker": "NVDA", "title": "NVIDIA CORP"},
        "1": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["User-Agent"].startswith("test-agent")
        return httpx.Response(200, json=payload)

    client = SecClient(
        "test-agent (test@example.com)",
        data_dir=tmp_path,
        min_interval=0,
        transport=httpx.MockTransport(handler),
    )
    entry = client.resolve("nvda")
    assert entry is not None
    assert entry["cik"] == "0001045810"
    assert client.suggest("AA")[0]["ticker"] == "AAPL"
    assert (tmp_path / "company_tickers.json").exists()
    client.close()
