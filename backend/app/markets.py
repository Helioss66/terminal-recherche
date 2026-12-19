"""Indices boursiers, taux de change, petrole et or."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Protocol

import httpx

from . import config
from .sources import DiskCache, SourceError, http_client

SERIES = (
    {
        "symbol": "SP500",
        "label": "S&P 500",
        "group": "indices",
        "unit": "points",
        "cnbc": ".SPX",
        "decimals": 2,
    },
    {
        "symbol": "NASDAQ",
        "label": "Nasdaq Composite",
        "group": "indices",
        "unit": "points",
        "cnbc": ".IXIC",
        "decimals": 2,
    },
    {
        "symbol": "DJIA",
        "label": "Dow Jones",
        "group": "indices",
        "unit": "points",
        "cnbc": ".DJI",
        "decimals": 2,
    },
    {
        "symbol": "CAC40",
        "label": "CAC 40",
        "group": "indices",
        "unit": "points",
        "cnbc": ".FCHI",
        "decimals": 2,
    },
    {
        "symbol": "DAX",
        "label": "DAX",
        "group": "indices",
        "unit": "points",
        "cnbc": ".GDAXI",
        "decimals": 2,
    },
    {
        "symbol": "NIKKEI",
        "label": "Nikkei 225",
        "group": "indices",
        "unit": "points",
        "cnbc": ".N225",
        "decimals": 2,
    },
    {
        "symbol": "EURUSD",
        "label": "EUR / USD",
        "group": "changes",
        "unit": "ratio",
        "fred": "DEXUSEU",
        "decimals": 4,
    },
    {
        "symbol": "USDJPY",
        "label": "USD / JPY",
        "group": "changes",
        "unit": "ratio",
        "fred": "DEXJPUS",
        "decimals": 2,
    },
    {
        "symbol": "GBPUSD",
        "label": "GBP / USD",
        "group": "changes",
        "unit": "ratio",
        "fred": "DEXUSUK",
        "decimals": 4,
    },
    {
        "symbol": "USDCNY",
        "label": "USD / CNY",
        "group": "changes",
        "unit": "ratio",
        "fred": "DEXCHUS",
        "decimals": 4,
    },
    {
        "symbol": "BRENT",
        "label": "Brent",
        "group": "matieres",
        "unit": "USD/baril",
        "fred": "DCOILBRENTEU",
        "decimals": 2,
    },
    {
        "symbol": "WTI",
        "label": "WTI",
        "group": "matieres",
        "unit": "USD/baril",
        "fred": "DCOILWTICO",
        "decimals": 2,
    },
    {
        "symbol": "XAU",
        "label": "Or (once)",
        "group": "matieres",
        "unit": "USD/once",
        "live": "gold",
        "decimals": 2,
    },
)

GROUPS = (
    {"key": "indices", "label": "Indices boursiers"},
    {"key": "changes", "label": "Taux de change"},
    {"key": "matieres", "label": "Matieres premieres"},
)


class SnapshotStore(Protocol):
    """Ce que le service attend pour garder l'historique de l'or."""

    def save_market_snapshot(self, symbol: str, observed_at: datetime, price: float) -> None: ...

    def market_snapshots(
        self, symbol: str, limit: int = 500
    ) -> list[tuple[datetime, float]]: ...


def _number(value: Any) -> float | None:
    """Lit un nombre CNBC : "8,230.29", "-1.13%", "25,315.60"."""
    if value is None:
        return None
    text = str(value).replace(",", "").replace("%", "").replace("+", "").strip()
    if not text or text in {"--", "N/A"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


class MarketsService:
    """CNBC pour les indices, FRED pour les series quotidiennes, gold-api pour l'or."""

    def __init__(
        self,
        data_dir: Path,
        snapshots: SnapshotStore | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 25.0,
    ) -> None:
        self.cache = DiskCache(Path(data_dir) / "cache")
        self.snapshots = snapshots
        self._http = http_client(transport, timeout)

    def close(self) -> None:
        self._http.close()

    def payload(self, refresh: bool = False) -> dict[str, Any]:
        quotes, quote_warning = self._cnbc_quotes(refresh)
        items: list[dict[str, Any]] = []
        warnings: list[str] = []
        if quote_warning:
            warnings.append(quote_warning)

        for series in SERIES:
            try:
                if series.get("cnbc"):
                    item = self._cnbc_item(series, quotes, refresh)
                elif series.get("live") == "gold":
                    item = self._gold(series, refresh)
                else:
                    item = self._fred(series, refresh)
            except SourceError as exc:
                warnings.append(f"{series['label']} : {exc}")
                continue
            items.append(item)

        meta: dict[str, Any] = {
            "source": "CNBC (indices), FRED (changes et petrole) et gold-api.com (or)",
            "groups": list(GROUPS),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "history_days": config.MARKET_HISTORY_DAYS,
        }
        if warnings:
            meta["warning"] = " ".join(warnings)
        return {"items": items, "meta": meta}

    def _cnbc_quotes(self, refresh: bool) -> tuple[dict[str, dict[str, Any]], str | None]:
        key = "cnbc_quotes"
        cached = self.cache.load(key, config.MARKET_CACHE_SECONDS)
        if cached and cached[1] and not refresh:
            return cached[0], None

        symbols = "|".join(series["cnbc"] for series in SERIES if series.get("cnbc"))
        try:
            response = self._http.get(
                config.CNBC_QUOTE_URL,
                params={
                    "symbols": symbols,
                    "requestMethod": "itv",
                    "noform": 1,
                    "partnerId": 2,
                    "fund": 1,
                    "exthrs": 1,
                    "output": "json",
                    "events": 1,
                },
            )
            response.raise_for_status()
            body = response.json()
            rows = ((body.get("FormattedQuoteResult") or {}).get("FormattedQuote")) or []
        except (httpx.HTTPError, ValueError, AttributeError, TypeError):
            if cached:
                return cached[0], "CNBC injoignable : dernieres valeurs en cache."
            return {}, "CNBC injoignable : indices indisponibles pour le moment."

        quotes: dict[str, dict[str, Any]] = {}
        for row in rows:
            if not isinstance(row, dict) or row.get("code") not in (0, "0"):
                continue
            symbol = str(row.get("symbol") or "")
            if not symbol:
                continue
            quotes[symbol] = {
                "last": _number(row.get("last")),
                "change": _number(row.get("change")),
                "change_pct": _number(row.get("change_pct")),
                "date": row.get("last_time") or None,
            }
        if not quotes:
            return {}, "CNBC n'a renvoye aucun indice."
        self.cache.store(key, quotes)
        return quotes, None

    def _cnbc_item(
        self,
        series: dict[str, Any],
        quotes: dict[str, dict[str, Any]],
        refresh: bool,
    ) -> dict[str, Any]:
        points = self._cnbc_history(series["cnbc"], refresh)
        quote = quotes.get(series["cnbc"]) or {}

        value = quote.get("last")
        date = quote.get("date")
        if value is None and points:
            value = points[-1]["value"]
            date = points[-1]["date"]

        change = quote.get("change")
        change_pct = quote.get("change_pct")
        if (change is None or change_pct is None) and len(points) > 1:
            previous = points[-2]["value"]
            if previous:
                change = points[-1]["value"] - previous
                change_pct = change / previous * 100

        return {
            "symbol": series["symbol"],
            "label": series["label"],
            "group": series["group"],
            "unit": series["unit"],
            "decimals": series["decimals"],
            "value": value,
            "date": date,
            "change": change,
            "change_pct": change_pct,
            "points": points,
            "source": "CNBC",
        }

    def _cnbc_history(self, symbol: str, refresh: bool) -> list[dict[str, Any]]:
        key = f"cnbc_{symbol}"
        cached = self.cache.load(key, config.MARKET_CACHE_SECONDS)
        if cached and cached[1] and not refresh:
            return cached[0][-config.MARKET_HISTORY_DAYS :]

        try:
            response = self._http.get(config.CNBC_CHART_URL, params={"symbol": symbol})
            response.raise_for_status()
            body = response.json()
            bars = ((body.get("barData") or {}).get("priceBars")) or []
            points: list[dict[str, Any]] = []
            for bar in bars:
                stamp = str(bar.get("tradeTime") or "")
                value = _number(bar.get("close"))
                if len(stamp) < 8 or value is None:
                    continue
                points.append(
                    {"date": f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]}", "value": value}
                )
            if not points:
                raise ValueError("serie vide")
            self.cache.store(key, points)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            if not cached:
                return []
            points = cached[0]
        return points[-config.MARKET_HISTORY_DAYS :]

    def _fred(self, series: dict[str, Any], refresh: bool) -> dict[str, Any]:
        key = f"fred_{series['fred']}"
        cached = self.cache.load(key, config.MARKET_CACHE_SECONDS)
        if cached and cached[1] and not refresh:
            points = cached[0]
        else:
            try:
                points = self._fetch_fred(series["fred"])
                self.cache.store(key, points)
            except (httpx.HTTPError, ValueError, IndexError) as exc:
                if not cached:
                    raise SourceError("serie indisponible pour le moment.") from exc
                points = cached[0]

        points = points[-config.MARKET_HISTORY_DAYS :]
        return self._item(series, points, source="FRED (St. Louis Fed)")

    def _fetch_fred(self, fred_id: str) -> list[dict[str, Any]]:
        start = (
            datetime.now(timezone.utc) - timedelta(days=config.MARKET_HISTORY_DAYS * 2)
        ).date()
        response = self._http.get(
            config.FRED_CSV_URL,
            params={"id": fred_id, "cosd": start.isoformat()},
        )
        response.raise_for_status()
        lines = response.text.strip().splitlines()
        if len(lines) < 2 or lines[0].startswith("<"):
            raise ValueError("csv inattendu")

        points: list[dict[str, Any]] = []
        for line in lines[1:]:
            parts = line.split(",")
            if len(parts) < 2:
                continue
            day = parts[0].strip()
            raw = parts[1].strip()
            if not day or not raw or raw == ".":
                continue
            try:
                points.append({"date": day, "value": float(raw)})
            except ValueError:
                continue
        if not points:
            raise ValueError("serie vide")
        return points

    def _gold(self, series: dict[str, Any], refresh: bool) -> dict[str, Any]:
        key = "gold_spot"
        cached = self.cache.load(key, 60)
        if cached and cached[1] and not refresh:
            price = float(cached[0]["price"])
            stamp = str(cached[0]["timestamp"])
        else:
            try:
                response = self._http.get(config.GOLD_PRICE_URL)
                response.raise_for_status()
                body = response.json()
                price = float(body["price"])
                stamp = str(body.get("updatedAt") or datetime.now(timezone.utc).isoformat())
                self.cache.store(key, {"price": price, "timestamp": stamp})
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                if not cached:
                    raise SourceError("cours de l'or indisponible.") from exc
                price = float(cached[0]["price"])
                stamp = str(cached[0]["timestamp"])

        points = self._gold_history(price, stamp, refresh)
        return self._item(series, points, source="gold-api.com (spot)", compare_by_day=True)

    def _gold_history(self, price: float, stamp: str, refresh: bool) -> list[dict[str, Any]]:
        try:
            observed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        except ValueError:
            observed = datetime.now(timezone.utc)
        if observed.tzinfo is None:
            observed = observed.replace(tzinfo=timezone.utc)

        # Les points gardes en local servent de secours si Yahoo ne repond pas.
        if self.snapshots is not None:
            self.snapshots.save_market_snapshot("XAU", observed, price)

        daily = self._gold_daily(refresh)
        if daily:
            day = observed.date().isoformat()
            points = [
                point for point in daily if str(point["date"])[:10] < day
            ][-config.MARKET_HISTORY_DAYS :]
            points.append({"date": observed.isoformat(), "value": price})
            return points[-config.MARKET_HISTORY_DAYS :]

        if self.snapshots is not None:
            rows = self.snapshots.market_snapshots("XAU", limit=config.MARKET_HISTORY_DAYS)
            points = [
                {"date": moment.isoformat(), "value": float(value)} for moment, value in rows
            ]
            if points:
                return points
        return [{"date": observed.isoformat(), "value": price}]

    def _gold_daily(self, refresh: bool) -> list[dict[str, Any]]:
        """Cloture quotidienne de l'or sur 6 mois, mise en cache 6 h."""
        key = "gold_daily"
        cached = self.cache.load(key, config.GOLD_HISTORY_CACHE_SECONDS)
        if cached and cached[1] and not refresh:
            return cached[0]
        for fetch in (self._gold_daily_yahoo, self._gold_daily_kraken):
            try:
                points = fetch()
            except (httpx.HTTPError, ValueError, KeyError, TypeError, IndexError):
                continue
            if points:
                self.cache.store(key, points)
                return points
        return cached[0] if cached else []

    def _gold_daily_yahoo(self) -> list[dict[str, Any]]:
        response = self._http.get(
            config.GOLD_HISTORY_URL,
            params={"range": "6mo", "interval": "1d"},
            timeout=10.0,
        )
        response.raise_for_status()
        body = response.json()
        result = (body.get("chart") or {}).get("result") or []
        stamps = result[0].get("timestamp") or []
        closes = ((result[0].get("indicators") or {}).get("quote") or [{}])[0].get(
            "close"
        ) or []
        points: list[dict[str, Any]] = []
        for moment, close in zip(stamps, closes):
            value = _number(close)
            if value is None:
                continue
            day = datetime.fromtimestamp(int(moment), timezone.utc).date().isoformat()
            points.append({"date": day, "value": value})
        if not points:
            raise ValueError("serie vide")
        points.sort(key=lambda point: point["date"])
        return points

    def _gold_daily_kraken(self) -> list[dict[str, Any]]:
        """Secours : cloture quotidienne de PAXG (1 once d'or) sur Kraken."""
        response = self._http.get(
            config.GOLD_HISTORY_BACKUP_URL,
            params={"pair": "PAXGUSD", "interval": 1440},
            timeout=10.0,
        )
        response.raise_for_status()
        body = response.json()
        if body.get("error"):
            raise ValueError("reponse Kraken en erreur")
        result = body.get("result") or {}
        rows = next((value for name, value in result.items() if name != "last"), None)
        if not isinstance(rows, list):
            raise ValueError("serie vide")
        points: list[dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, list) or len(row) < 5:
                continue
            value = _number(row[4])
            if value is None:
                continue
            day = datetime.fromtimestamp(int(row[0]), timezone.utc).date().isoformat()
            points.append({"date": day, "value": value})
        if not points:
            raise ValueError("serie vide")
        points = points[-config.MARKET_HISTORY_DAYS :]
        points.sort(key=lambda point: point["date"])
        return points

    def _item(
        self,
        series: dict[str, Any],
        points: list[dict[str, Any]],
        *,
        source: str,
        compare_by_day: bool = False,
    ) -> dict[str, Any]:
        last = points[-1] if points else None
        previous = None
        if last and len(points) > 1:
            if compare_by_day:
                last_day = str(last["date"])[:10]
                previous = next(
                    (
                        point
                        for point in reversed(points[:-1])
                        if str(point["date"])[:10] < last_day
                    ),
                    None,
                )
            else:
                previous = points[-2]

        change = None
        change_pct = None
        if last and previous and previous["value"]:
            change = last["value"] - previous["value"]
            change_pct = change / previous["value"] * 100

        return {
            "symbol": series["symbol"],
            "label": series["label"],
            "group": series["group"],
            "unit": series["unit"],
            "decimals": series["decimals"],
            "value": last["value"] if last else None,
            "date": last["date"] if last else None,
            "change": change,
            "change_pct": change_pct,
            "points": points,
            "source": source,
        }
