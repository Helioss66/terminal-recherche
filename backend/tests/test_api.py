from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config
from app.main import app, get_sec_client
from app.sec import SecClient

FIXTURE = Path(__file__).parent / "fixtures" / "submissions_test.json"
FACTS_FIXTURE = Path(__file__).parent / "fixtures" / "companyfacts_test.json"
TICKERS = {
    "0": {"cik_str": 1045810, "ticker": "NVDA", "title": "NVIDIA CORP"},
    "1": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
}


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    raw = json.loads(FIXTURE.read_text(encoding="utf-8"))
    facts = json.loads(FACTS_FIXTURE.read_text(encoding="utf-8"))

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "company_tickers" in url:
            return httpx.Response(200, json=TICKERS)
        if "companyfacts" in url and "CIK0001045810" in url:
            return httpx.Response(200, json=facts)
        if "CIK0001045810" in url:
            return httpx.Response(200, json=raw)
        return httpx.Response(404, json={})

    sec = SecClient(
        "test-agent (test@example.com)",
        data_dir=tmp_path,
        min_interval=0,
        transport=httpx.MockTransport(handler),
    )
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "terminal.duckdb")
    monkeypatch.setattr(config, "SEC_CONTACT_EMAIL", "test@example.com")
    app.dependency_overrides[get_sec_client] = lambda: sec
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    sec.close()


def test_company_screen_returns_eight_or_fewer_filings(client: TestClient) -> None:
    response = client.get("/api/company/nvda")
    assert response.status_code == 200
    body = response.json()

    assert body["company"]["ticker"] == "NVDA"
    assert body["company"]["name"] == "NVIDIA CORP"
    assert body["company"]["sic_description"] == "Semiconductors & Related Devices"
    assert len(body["filings"]) == 7
    assert body["meta"]["source"] == "SEC EDGAR"
    assert body["meta"]["cached"] is False

    newest = body["filings"][0]
    assert newest["form"] == "8-K"
    assert newest["available_at"] == "2026-01-08T16:05:00+00:00"
    assert newest["url"].startswith("https://www.sec.gov/Archives/edgar/data/1045810/")


def test_key_filings_skip_insider_forms(client: TestClient) -> None:
    body = client.get("/api/company/NVDA").json()
    forms = [filing["form"] for filing in body["key_filings"]]
    assert "4" not in forms
    assert "10-K" in forms


def test_second_call_is_served_from_cache(client: TestClient) -> None:
    client.get("/api/company/NVDA")
    body = client.get("/api/company/NVDA").json()
    assert body["meta"]["cached"] is True
    assert body["meta"]["fetched_at"].endswith("+00:00")


def test_refresh_twice_rewrites_the_same_company(client: TestClient) -> None:
    """Un second enregistrement de la meme societe ne doit pas casser la cle primaire."""
    assert client.get("/api/company/NVDA", params={"refresh": "true"}).status_code == 200
    assert client.get("/api/company/NVDA", params={"refresh": "true"}).status_code == 200
    assert client.get("/api/finances/NVDA", params={"refresh": "true"}).status_code == 200


def test_unknown_ticker_returns_suggestions(client: TestClient) -> None:
    response = client.get("/api/company/NVDX")
    assert response.status_code == 404
    body = response.json()
    assert "NVDX" in body["detail"]
    assert "suggestions" in body


def test_invalid_ticker_is_rejected(client: TestClient) -> None:
    response = client.get("/api/company/%20")
    assert response.status_code == 400


def test_sec_refusal_returns_clear_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="no contact")

    sec = SecClient(
        "test-agent (test@example.com)",
        data_dir=tmp_path,
        min_interval=0,
        transport=httpx.MockTransport(handler),
    )
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "empty.duckdb")
    app.dependency_overrides[get_sec_client] = lambda: sec
    try:
        with TestClient(app) as test_client:
            response = test_client.get("/api/company/NVDA")
    finally:
        app.dependency_overrides.clear()
        sec.close()

    assert response.status_code == 502
    assert "SEC_CONTACT_EMAIL" in response.json()["detail"]


def test_as_of_hides_filing_one_second_before_acceptance(client: TestClient) -> None:
    """Le 8-K est accepte le 2026-01-08 a 16:05:00 UTC. Une seconde avant, il n'existe pas."""
    accession = "0001045810-26-000002"

    before = client.get("/api/company/NVDA", params={"as_of": "2026-01-08T16:04:59Z"})
    assert before.status_code == 200
    hidden = [filing["accession_number"] for filing in before.json()["filings"]]
    assert accession not in hidden

    at = client.get("/api/company/NVDA", params={"as_of": "2026-01-08T16:05:00Z"})
    assert at.status_code == 200
    published = [filing["accession_number"] for filing in at.json()["filings"]]
    assert accession in published


NEWEST_STAMP = "2025-02-26T21:14:32Z"


def test_finances_hide_number_one_second_before_acceptance(client: TestClient) -> None:
    """Les chiffres du 10-K sortent a 21:14:32. Une seconde avant, ils sont masques."""
    before = client.get("/api/finances/NVDA", params={"as_of": "2025-02-26T21:14:31Z"})
    assert before.status_code == 200
    # L'exercice 2024 est deja publie (depot du 2024-02-21). Celui de 2025 ne l'est pas encore.
    assert [period["period_end"] for period in before.json()["annual"]] == ["2024-01-28"]

    at = client.get("/api/finances/NVDA", params={"as_of": NEWEST_STAMP})
    assert at.status_code == 200
    best = at.json()["annual"][0]
    assert best["period_end"] == "2025-01-26"
    revenue = best["values"]["revenue"]
    assert revenue["value"] == 130497000000.0
    assert revenue["available_at_source"] == "acceptance"
    assert revenue["available_at"].startswith("2025-02-26T21:14:32")


def test_every_number_carries_available_at(client: TestClient) -> None:
    body = client.get("/api/finances/NVDA").json()
    assert body["annual"]
    assert body["quarterly"]
    for section in ("annual", "quarterly"):
        for period in body[section]:
            assert period["values"]
            for value in period["values"].values():
                assert value["available_at"].endswith("Z") or value["available_at"].endswith(
                    "+00:00"
                )
                assert value["available_at_source"] in {"acceptance", "filing_date_fallback"}


def test_annual_and_quarterly_periods_are_separated(client: TestClient) -> None:
    body = client.get("/api/finances/NVDA").json()
    assert [p["period_end"] for p in body["annual"]] == ["2025-01-26", "2024-01-28"]
    assert [p["period_end"] for p in body["quarterly"]] == ["2025-07-27"]
    assert body["annual"][0]["days"] == 364
    assert body["quarterly"][0]["days"] == 91


def test_repeated_number_keeps_first_publication_time(client: TestClient) -> None:
    """Le meme chiffre repris en comparatif plus tard garde sa premiere date."""
    annual = client.get("/api/finances/NVDA").json()["annual"]
    period = next(item for item in annual if item["period_end"] == "2025-01-26")
    revenue = period["values"]["revenue"]
    assert revenue["value"] == 130497000000.0
    assert revenue["available_at"].startswith("2025-02-26T21:14:32")
    assert revenue["accession_number"] == "0001045810-25-000042"


def test_margins_are_computed_from_reported_numbers(client: TestClient) -> None:
    annual = client.get("/api/finances/NVDA").json()["annual"]
    values = annual[0]["values"]

    gross = values["gross_margin"]
    assert round(gross["value"], 2) == round(97858000000 / 130497000000 * 100, 2)
    assert gross["unit"] == "%"
    assert gross["computed"] is True
    assert gross["available_at"].startswith("2025-02-26T21:14:32")

    operating = values["operating_margin"]
    assert round(operating["value"], 2) == round(81453000000 / 130497000000 * 100, 2)

    net = values["net_margin"]
    assert round(net["value"], 2) == round(72880000000 / 130497000000 * 100, 2)


def test_annual_growth_compares_with_previous_year(client: TestClient) -> None:
    annual = client.get("/api/finances/NVDA").json()["annual"]
    growth = annual[0]["values"]["revenue_growth"]
    expected = (130497000000 - 60922000000) / 60922000000 * 100
    assert round(growth["value"], 2) == round(expected, 2)
    assert growth["unit"] == "%"
    assert growth["available_at"].startswith("2025-02-26T21:14:32")
    assert "revenue_growth" not in annual[-1]["values"]


def test_free_cash_flow_is_computed_from_operating_cash_flow(client: TestClient) -> None:
    annual = client.get("/api/finances/NVDA").json()["annual"]
    fcf = annual[0]["values"]["free_cash_flow"]
    assert fcf["value"] == 64109000000.0 - 3236000000.0
    assert fcf["computed"] is True
    assert fcf["available_at_source"] == "acceptance"


def test_filing_without_acceptance_time_is_marked_estimated(client: TestClient) -> None:
    annual = client.get("/api/finances/NVDA").json()["annual"]
    old = next(period for period in annual if period["period_end"] == "2024-01-28")
    revenue = old["values"]["revenue"]
    assert revenue["available_at_source"] == "filing_date_fallback"
    assert revenue["available_at"].startswith("2024-02-21T23:59:59")


def test_invalid_as_of_is_rejected(client: TestClient) -> None:
    response = client.get("/api/company/NVDA", params={"as_of": "pas-une-date"})
    assert response.status_code == 400
    assert "AS OF" in response.json()["detail"]


def test_health_reports_contact_state(client: TestClient) -> None:
    body = client.get("/api/health").json()
    assert body["ok"] is True
    assert body["contact_configured"] is True
