from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app import config
from app.db import Database
from app.main import app, get_macro_service, get_markets_service
from app.macro import MacroService
from app.markets import MarketsService

WORLD_BANK_ROWS = {
    "NY.GDP.MKTP.CD": [
        {"countryiso3code": "USA", "date": "2024", "value": 29_000.0},
        {"countryiso3code": "USA", "date": "2025", "value": 30_000.0},
        {"countryiso3code": "FRA", "date": "2025", "value": 3_200.0},
        {"countryiso3code": "FRA", "date": "2024", "value": None},
    ],
    "NY.GDP.MKTP.KD.ZG": [
        {"countryiso3code": "USA", "date": "2025", "value": 2.1},
        {"countryiso3code": "FRA", "date": "2025", "value": 0.8},
    ],
}

CNBC_QUOTES = {
    ".SPX": ("7,066.17", "12.30", "+0.28%", "2026-12-11"),
    ".IXIC": ("23,587.96", "253.62", "+1.09%", "2026-12-11"),
    ".DJI": ("48,993.88", "-152.11", "-0.31%", "2026-12-11"),
    ".FCHI": ("8,230.29", "-30.55", "-0.37%", "2026-12-11"),
    ".GDAXI": ("25,315.60", "-289.45", "-1.13%", "2026-12-11"),
    ".N225": ("57,564.61", "-2,248.00", "-3.76%", "2026-12-11"),
    "EUR=": ("1.0665", "UNCH", "UNCH", "2026-12-11T16:59:00.000-0500"),
    "JPY=": ("161.78", "+0.27", "+0.17%", "2026-12-11T16:59:00.000-0500"),
    "GBP=": ("1.2771", "-0.0015", "-0.1175%", "2026-12-11T16:59:00.000-0500"),
    "CNY=": ("6.703", "-0.0022", "-0.0328%", "2026-12-11T16:59:00.000-0500"),
    "@LCO.1": ("90.02", "UNCH", "UNCH", "2026-12-11T06:00:00.000+0100"),
    "@CL.1": ("81.60", "+0.09", "+0.11%", "2026-12-11T16:59:00.000-0500"),
}


def _world_bank(request: httpx.Request) -> httpx.Response:
    indicator = str(request.url).split("/indicator/")[1].split("?")[0]
    rows = [
        {
            "indicator": {"id": indicator},
            "countryiso3code": row["countryiso3code"],
            "date": row["date"],
            "value": row["value"],
        }
        for row in WORLD_BANK_ROWS.get(indicator, [])
    ]
    return httpx.Response(200, json=[{"lastupdated": "2026-11-11"}, rows])


def _cnbc_quote(request: httpx.Request) -> httpx.Response:
    wanted = (request.url.params.get("symbols") or "").split("|")
    rows = [
        {
            "symbol": symbol,
            "code": 0,
            "name": symbol,
            "last": values[0],
            "change": values[1],
            "change_pct": values[2],
            "last_time": values[3],
        }
        for symbol, values in CNBC_QUOTES.items()
        if symbol in wanted
    ]
    return httpx.Response(200, json={"FormattedQuoteResult": {"FormattedQuote": rows}})


def _cnbc_chart(request: httpx.Request) -> httpx.Response:
    bars = [
        {"close": "100.0", "tradeTime": "20261210000000"},
        {"close": "110.0", "tradeTime": "20261211000000"},
    ]
    return httpx.Response(200, json={"barData": {"priceBars": bars}})


def _gold(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200, json={"price": 3700.0, "updatedAt": "2026-12-13T09:00:00Z"}
    )


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "terminal.duckdb")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "worldbank.org" in url:
            return _world_bank(request)
        if "quote.cnbc.com" in url:
            return _cnbc_quote(request)
        if "ts-api.cnbc.com" in url:
            return _cnbc_chart(request)
        if "gold-api.com" in url:
            return _gold(request)
        if "finance.yahoo.com" in url:
            return httpx.Response(
                200,
                json={
                    "chart": {
                        "result": [
                            {
                                "timestamp": [1796947200, 1797033600],
                                "indicators": {
                                    "quote": [{"close": [3610.0, 3620.0]}]
                                },
                            }
                        ]
                    }
                },
            )
        return httpx.Response(404, json={})

    transport = httpx.MockTransport(handler)
    macro = MacroService(tmp_path, transport=transport)
    markets = MarketsService(
        tmp_path, snapshots=Database(tmp_path / "terminal.duckdb"), transport=transport
    )
    app.dependency_overrides[get_macro_service] = lambda: macro
    app.dependency_overrides[get_markets_service] = lambda: markets
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    macro.close()
    markets.close()


def test_gdp_returns_selected_countries_and_companies(client: TestClient) -> None:
    body = client.get("/api/macro/gdp", params={"countries": "USA,FRA"}).json()

    assert [country["code"] for country in body["countries"]] == ["USA", "FRA"]
    usa = body["countries"][0]
    assert usa["name"] == "Etats-Unis"
    assert [point["year"] for point in usa["gdp"]] == [2024, 2025]
    assert usa["gdp"][-1]["value"] == 30_000.0
    assert usa["growth"][0]["value"] == 2.1
    assert usa["companies"][0]["ticker_us"] == "AAPL"

    # La France n'a pas de chiffre 2024 : la ligne manque, sans planter.
    assert [point["year"] for point in body["countries"][1]["gdp"]] == [2025]

    assert body["meta"]["source"] == "Banque mondiale"
    assert {"code": "CHN", "name": "Chine"} in body["meta"]["catalog"]


def test_gdp_uses_default_countries(client: TestClient) -> None:
    body = client.get("/api/macro/gdp").json()
    codes = [country["code"] for country in body["countries"]]
    assert codes == list(config.MACRO_DEFAULT_COUNTRIES)


def test_unknown_country_is_rejected(client: TestClient) -> None:
    response = client.get("/api/macro/gdp", params={"countries": "XYZ"})
    assert response.status_code == 400
    assert "XYZ" in response.json()["detail"]


def test_markets_returns_six_indices(client: TestClient) -> None:
    body = client.get("/api/markets").json()
    items = {item["symbol"]: item for item in body["items"]}

    for symbol, label in (
        ("SP500", "S&P 500"),
        ("NASDAQ", "Nasdaq Composite"),
        ("DJIA", "Dow Jones"),
        ("CAC40", "CAC 40"),
        ("DAX", "DAX"),
        ("NIKKEI", "Nikkei 225"),
    ):
        assert items[symbol]["label"] == label
        assert items[symbol]["source"] == "CNBC"
        assert items[symbol]["value"] is not None

    assert items["CAC40"]["value"] == 8230.29
    assert items["DAX"]["change_pct"] == -1.13
    assert items["NIKKEI"]["value"] == 57564.61
    assert items["CAC40"]["date"] == "2026-12-11"
    assert len(items["CAC40"]["points"]) == 2


def test_markets_returns_changes_and_commodities(client: TestClient) -> None:
    body = client.get("/api/markets").json()
    items = {item["symbol"]: item for item in body["items"]}

    assert items["EURUSD"]["value"] == 1.0665
    assert items["EURUSD"]["source"] == "CNBC"
    assert items["BRENT"]["unit"] == "USD/baril"
    assert items["XAU"]["value"] == 3700.0
    assert len(body["items"]) == 13


def test_changes_and_oil_come_from_cnbc(client: TestClient) -> None:
    body = client.get("/api/markets").json()
    items = {item["symbol"]: item for item in body["items"]}

    assert "warning" not in body["meta"]
    assert (
        body["meta"]["source"]
        == "CNBC (indices, changes et petrole) et gold-api.com (or)"
    )
    # Chez CNBC, "UNCH" veut dire cours inchange : la variation vaut zero.
    assert items["EURUSD"]["change"] == 0.0
    assert items["EURUSD"]["change_pct"] == 0.0
    assert items["EURUSD"]["points"] == [
        {"date": "2026-12-10", "value": 100.0},
        {"date": "2026-12-11", "value": 110.0},
    ]
    assert items["USDJPY"]["value"] == 161.78
    assert items["USDJPY"]["change"] == 0.27
    assert items["GBPUSD"]["change_pct"] == -0.1175
    assert items["USDCNY"]["value"] == 6.703
    for symbol, value in (("BRENT", 90.02), ("WTI", 81.6)):
        assert items[symbol]["source"] == "CNBC"
        assert items[symbol]["value"] == value
        assert items[symbol]["unit"] == "USD/baril"
        assert len(items[symbol]["points"]) == 2


def test_gold_curve_uses_daily_history_and_spot(client: TestClient) -> None:
    body = client.get("/api/markets").json()
    gold = next(item for item in body["items"] if item["symbol"] == "XAU")

    assert gold["value"] == 3700.0
    assert [point["date"] for point in gold["points"]] == [
        "2026-12-11",
        "2026-12-12",
        "2026-12-13T09:00:00+00:00",
    ]
    assert [point["value"] for point in gold["points"]] == [3610.0, 3620.0, 3700.0]
    # La variation compare le spot du jour a la cloture de la veille.
    assert gold["change"] == 80.0
    assert round(gold["change_pct"], 2) == 2.21


def test_gold_curve_falls_back_to_snapshots_without_yahoo(
    client: TestClient, tmp_path: Path
) -> None:
    from datetime import datetime, timezone

    db = Database(tmp_path / "terminal.duckdb")
    db.save_market_snapshot("XAU", datetime(2026, 12, 12, 12, tzinfo=timezone.utc), 3600.0)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "finance.yahoo.com" in url:
            return httpx.Response(503, text="down")
        if "gold-api.com" in url:
            return _gold(request)
        return httpx.Response(404, json={})

    markets = MarketsService(
        tmp_path, snapshots=db, transport=httpx.MockTransport(handler)
    )
    app.dependency_overrides[get_markets_service] = lambda: markets
    try:
        body = client.get("/api/markets").json()
    finally:
        app.dependency_overrides.pop(get_markets_service, None)
        markets.close()

    gold = next(item for item in body["items"] if item["symbol"] == "XAU")
    assert gold["value"] == 3700.0
    assert gold["change"] == 100.0
    assert len(gold["points"]) == 2


def test_gold_curve_falls_back_to_kraken_without_yahoo(
    client: TestClient, tmp_path: Path
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "finance.yahoo.com" in url:
            return httpx.Response(429, text="too many requests")
        if "api.kraken.com" in url:
            rows = [
                [1796947200, "3600", "3620", "3590", "3610.5", "3612", "10", 5],
                [1797033600, "3610", "3640", "3600", "3625.0", "3622", "10", 5],
                [1797120000, "3625", "3660", "3620", "3640.0", "3641", "10", 5],
            ]
            return httpx.Response(
                200, json={"error": [], "result": {"PAXGUSD": rows, "last": 1797120000}}
            )
        if "gold-api.com" in url:
            return _gold(request)
        return httpx.Response(404, json={})

    markets = MarketsService(tmp_path, transport=httpx.MockTransport(handler))
    app.dependency_overrides[get_markets_service] = lambda: markets
    try:
        body = client.get("/api/markets").json()
    finally:
        app.dependency_overrides.pop(get_markets_service, None)
        markets.close()

    gold = next(item for item in body["items"] if item["symbol"] == "XAU")
    assert [point["date"] for point in gold["points"]] == [
        "2026-12-11",
        "2026-12-12",
        "2026-12-13T09:00:00+00:00",
    ]
    assert [point["value"] for point in gold["points"]] == [3610.5, 3625.0, 3700.0]
    assert gold["change"] == 75.0


def test_cnbc_failure_falls_back_to_history(client: TestClient, tmp_path: Path) -> None:
    """Sans devis CNBC, la derniere cloture de la courbe sert de valeur."""

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "quote.cnbc.com" in url:
            return httpx.Response(503, text="down")
        if "ts-api.cnbc.com" in url:
            return _cnbc_chart(request)
        if "gold-api.com" in url:
            return _gold(request)
        return httpx.Response(404, json={})

    markets = MarketsService(
        tmp_path,
        snapshots=Database(tmp_path / "terminal.duckdb"),
        transport=httpx.MockTransport(handler),
    )
    app.dependency_overrides[get_markets_service] = lambda: markets
    try:
        response = client.get("/api/markets")
    finally:
        app.dependency_overrides.pop(get_markets_service, None)
        markets.close()

    assert response.status_code == 200
    body = response.json()
    sp500 = next(item for item in body["items"] if item["symbol"] == "SP500")
    assert sp500["value"] == 110.0
    assert sp500["change"] == 10.0
    assert "CNBC injoignable" in body["meta"]["warning"]


def test_market_series_failure_keeps_other_items(
    client: TestClient, tmp_path: Path
) -> None:
    def broken(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="down")

    markets = MarketsService(
        tmp_path,
        snapshots=Database(tmp_path / "terminal.duckdb"),
        transport=httpx.MockTransport(broken),
    )
    app.dependency_overrides[get_markets_service] = lambda: markets
    try:
        response = client.get("/api/markets")
    finally:
        app.dependency_overrides.pop(get_markets_service, None)
        markets.close()

    assert response.status_code == 200
    assert "warning" in response.json()["meta"]
