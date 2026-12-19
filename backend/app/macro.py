"""PIB des pays (Banque mondiale) et principales entreprises cotees."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from . import config
from .sources import DiskCache, SourceError, UnknownCountryError, http_client

# Liste courte et stable. Les entreprises sont un repere, pas une analyse.
COUNTRIES = (
    {
        "code": "USA",
        "name": "Etats-Unis",
        "companies": (
            {"name": "Apple", "ticker": "AAPL", "ticker_us": "AAPL"},
            {"name": "Microsoft", "ticker": "MSFT", "ticker_us": "MSFT"},
            {"name": "Nvidia", "ticker": "NVDA", "ticker_us": "NVDA"},
        ),
    },
    {
        "code": "CHN",
        "name": "Chine",
        "companies": (
            {"name": "Tencent", "ticker": "700.HK", "ticker_us": None},
            {"name": "Alibaba", "ticker": "9988.HK", "ticker_us": "BABA"},
            {"name": "Kweichow Moutai", "ticker": "600519.SS", "ticker_us": None},
        ),
    },
    {
        "code": "DEU",
        "name": "Allemagne",
        "companies": (
            {"name": "SAP", "ticker": "SAP.DE", "ticker_us": "SAP"},
            {"name": "Siemens", "ticker": "SIE.DE", "ticker_us": None},
            {"name": "Volkswagen", "ticker": "VOW3.DE", "ticker_us": None},
        ),
    },
    {
        "code": "JPN",
        "name": "Japon",
        "companies": (
            {"name": "Toyota", "ticker": "7203.T", "ticker_us": "TM"},
            {"name": "Sony", "ticker": "6758.T", "ticker_us": "SONY"},
            {"name": "Mitsubishi UFJ", "ticker": "8306.T", "ticker_us": "MUFG"},
        ),
    },
    {
        "code": "FRA",
        "name": "France",
        "companies": (
            {"name": "LVMH", "ticker": "MC.PA", "ticker_us": None},
            {"name": "TotalEnergies", "ticker": "TTE.PA", "ticker_us": "TTE"},
            {"name": "Sanofi", "ticker": "SAN.PA", "ticker_us": "SNY"},
        ),
    },
    {
        "code": "GBR",
        "name": "Royaume-Uni",
        "companies": (
            {"name": "AstraZeneca", "ticker": "AZN.L", "ticker_us": "AZN"},
            {"name": "Shell", "ticker": "SHEL.L", "ticker_us": "SHEL"},
            {"name": "HSBC", "ticker": "HSBA.L", "ticker_us": "HSBC"},
        ),
    },
    {
        "code": "IND",
        "name": "Inde",
        "companies": (
            {"name": "Reliance", "ticker": "RELIANCE.NS", "ticker_us": None},
            {"name": "Tata Consultancy", "ticker": "TCS.NS", "ticker_us": None},
            {"name": "HDFC Bank", "ticker": "HDFCBANK.NS", "ticker_us": "HDB"},
        ),
    },
    {
        "code": "BRA",
        "name": "Bresil",
        "companies": (
            {"name": "Petrobras", "ticker": "PETR4.SA", "ticker_us": "PBR"},
            {"name": "Vale", "ticker": "VALE3.SA", "ticker_us": "VALE"},
            {"name": "Itau Unibanco", "ticker": "ITUB4.SA", "ticker_us": "ITUB"},
        ),
    },
    {
        "code": "CAN",
        "name": "Canada",
        "companies": (
            {"name": "Royal Bank of Canada", "ticker": "RY.TO", "ticker_us": "RY"},
            {"name": "Shopify", "ticker": "SHOP.TO", "ticker_us": "SHOP"},
            {"name": "Enbridge", "ticker": "ENB.TO", "ticker_us": "ENB"},
        ),
    },
    {
        "code": "KOR",
        "name": "Coree du Sud",
        "companies": (
            {"name": "Samsung Electronics", "ticker": "005930.KS", "ticker_us": None},
            {"name": "SK Hynix", "ticker": "000660.KS", "ticker_us": None},
            {"name": "Hyundai Motor", "ticker": "005380.KS", "ticker_us": None},
        ),
    },
    {
        "code": "MEX",
        "name": "Mexique",
        "companies": (
            {"name": "America Movil", "ticker": "AMXB.MX", "ticker_us": "AMX"},
            {"name": "FEMSA", "ticker": "FEMSAUBD.MX", "ticker_us": None},
            {"name": "Grupo Mexico", "ticker": "GMEXICOB.MX", "ticker_us": None},
        ),
    },
    {
        "code": "ITA",
        "name": "Italie",
        "companies": (
            {"name": "Enel", "ticker": "ENEL.MI", "ticker_us": None},
            {"name": "Ferrari", "ticker": "RACE.MI", "ticker_us": "RACE"},
            {"name": "Intesa Sanpaolo", "ticker": "ISP.MI", "ticker_us": None},
        ),
    },
)

INDICATORS = {
    "gdp": "NY.GDP.MKTP.CD",  # PIB en dollars courants
    "growth": "NY.GDP.MKTP.KD.ZG",  # croissance annuelle en %
}

CATALOG = tuple({"code": country["code"], "name": country["name"]} for country in COUNTRIES)
_BY_CODE = {country["code"]: country for country in COUNTRIES}


class MacroService:
    """Deux appels a la Banque mondiale, mis en cache 12 h."""

    def __init__(
        self,
        data_dir: Path,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 25.0,
    ) -> None:
        self.cache = DiskCache(Path(data_dir) / "cache")
        self._http = http_client(transport, timeout)

    def close(self) -> None:
        self._http.close()

    def payload(self, codes: list[str] | None, refresh: bool = False) -> dict[str, Any]:
        selected = self._select(codes)
        current_year = datetime.now(timezone.utc).year
        start = current_year - config.MACRO_YEARS + 1

        gdp, gdp_warning, updated = self._indicator("gdp", selected, start, current_year, refresh)
        growth, growth_warning, _ = self._indicator(
            "growth", selected, start, current_year, refresh
        )

        countries = []
        for code in selected:
            country = _BY_CODE[code]
            countries.append(
                {
                    "code": code,
                    "name": country["name"],
                    "companies": [dict(company) for company in country["companies"]],
                    "gdp": gdp.get(code, []),
                    "growth": growth.get(code, []),
                }
            )

        meta: dict[str, Any] = {
            "source": "Banque mondiale",
            "indicators": {
                "gdp": "PIB en dollars courants",
                "growth": "Croissance annuelle du PIB en %",
            },
            "catalog": list(CATALOG),
            "default": list(config.MACRO_DEFAULT_COUNTRIES),
            "years": config.MACRO_YEARS,
            "period": [start, current_year],
            "last_updated": updated,
        }
        warning = gdp_warning or growth_warning
        if warning:
            meta["warning"] = warning
        return {"countries": countries, "meta": meta}

    def _select(self, codes: list[str] | None) -> list[str]:
        requested = [code.strip().upper() for code in (codes or []) if code.strip()]
        if not requested:
            return list(config.MACRO_DEFAULT_COUNTRIES)
        selected: list[str] = []
        for code in requested:
            if code not in _BY_CODE:
                raise UnknownCountryError(f"Pays inconnu : {code}.")
            if code not in selected:
                selected.append(code)
        return selected

    def _indicator(
        self,
        name: str,
        codes: list[str],
        start: int,
        end: int,
        refresh: bool,
    ) -> tuple[dict[str, list[dict[str, Any]]], str | None, str | None]:
        indicator = INDICATORS[name]
        key = f"worldbank_{indicator}_{'-'.join(codes)}_{start}_{end}"
        cached = self.cache.load(key, config.MACRO_CACHE_SECONDS)
        warning: str | None = None

        if cached and cached[1] and not refresh:
            document = cached[0]
        else:
            try:
                document = self._fetch(indicator, codes, start, end)
                self.cache.store(key, document)
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
                if not cached:
                    raise SourceError(
                        "La Banque mondiale ne repond pas. Reessaie dans un instant."
                    ) from exc
                document = cached[0]
                warning = "Banque mondiale injoignable : dernieres valeurs en cache."

        return document.get("series") or {}, warning, document.get("last_updated")

    def _fetch(
        self,
        indicator: str,
        codes: list[str],
        start: int,
        end: int,
    ) -> dict[str, Any]:
        # Un appel par pays, sans filtre de date : depuis decembre 2026, l'API
        # renvoie 502 des qu'on demande plusieurs pays ou un intervalle de dates.
        series: dict[str, list[dict[str, Any]]] = {code: [] for code in codes}
        last_updated: str | None = None
        for code in codes:
            body = self._fetch_country(indicator, code)
            meta = body[0] or {}
            rows = body[1] or []
            last_updated = last_updated or meta.get("lastupdated")
            for row in rows:
                if str(row.get("countryiso3code") or "").upper() != code:
                    continue
                value = row.get("value")
                if value is None:
                    continue
                year = int(row["date"])
                if year < start or year > end:
                    continue
                series[code].append({"year": year, "value": float(value)})

        for points in series.values():
            points.sort(key=lambda point: point["year"])
        return {"last_updated": last_updated, "series": series}

    def _fetch_country(self, indicator: str, code: str) -> list[Any]:
        """Un pays, deux essais. Un serveur de l'API peut rester bloque longtemps."""
        url = config.WORLD_BANK_URL.format(countries=code, indicator=indicator)
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                response = self._http.get(
                    url,
                    params={"format": "json", "per_page": 100},
                    timeout=8.0,
                )
                response.raise_for_status()
                body = response.json()
                if not isinstance(body, list) or len(body) < 2:
                    raise ValueError("reponse inattendue")
                return body
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                if attempt == 0:
                    time.sleep(0.5)
        raise last_error or ValueError("reponse inattendue")
