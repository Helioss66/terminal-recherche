"""API locale du terminal : un seul processus sur 127.0.0.1."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .db import COMPANY_FIELDS, Database, serialize_filing
from .financials import build_periods, metric_catalog, parse_companyfacts
from .macro import MacroService
from .markets import MarketsService
from .sec import SecClient, SecError, parse_company, parse_filings
from .sources import SourceError, UnknownCountryError

logger = logging.getLogger("terminal")

app = FastAPI(title=config.APP_NAME, version="0.2.0")

# Utile seulement pour le serveur de developpement Vite.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

_db: Database | None = None
_db_path: Path | None = None
_client: SecClient | None = None
_client_agent: str | None = None
_macro: MacroService | None = None
_markets: MarketsService | None = None


def get_db() -> Database:
    global _db, _db_path
    if _db is None or _db_path != config.DB_PATH:
        _db = Database(config.DB_PATH)
        _db_path = config.DB_PATH
    return _db


def get_sec_client() -> SecClient:
    global _client, _client_agent
    if _client is None or _client_agent != config.USER_AGENT:
        _client = SecClient(config.USER_AGENT)
        _client_agent = config.USER_AGENT
    return _client


def get_macro_service() -> MacroService:
    global _macro
    if _macro is None:
        _macro = MacroService(config.DATA_DIR)
    return _macro


def get_markets_service(db: Database = Depends(get_db)) -> MarketsService:
    global _markets
    if _markets is None:
        _markets = MarketsService(config.DATA_DIR, snapshots=db)
    return _markets


class _Problem(Exception):
    """Erreur deja traduite en reponse HTTP."""

    def __init__(self, status_code: int, content: dict[str, Any]) -> None:
        self.response = JSONResponse(status_code=status_code, content=content)


def _serialize_company(company: dict[str, Any]) -> dict[str, Any]:
    return {field: company.get(field) for field in COMPANY_FIELDS}


def _iso(value: Any) -> str | None:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    return None


def _clean_ticker(ticker: str) -> str:
    cleaned = ticker.strip().upper()
    if not cleaned or not cleaned.replace("-", "").replace(".", "").isalnum():
        raise _Problem(400, {"detail": "Ticker invalide. Exemple : NVDA."})
    return cleaned


def _parse_as_of(value: str | None) -> datetime | None:
    raw = (value or "").strip()
    if not raw:
        return None
    try:
        stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise _Problem(
            400,
            {"detail": "Date AS OF invalide. Exemple : 2026-01-08T16:05:00Z."},
        ) from exc
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc)


def _ensure_company(
    ticker: str,
    db: Database,
    client: SecClient,
    refresh: bool,
) -> tuple[dict[str, Any], bool, str | None]:
    """Charge la fiche et les depots, depuis la SEC ou depuis le cache local."""
    cached = db.get_company(ticker)
    served_from_cache = (
        cached is not None
        and not refresh
        and db.is_fresh(cached, config.COMPANY_CACHE_TTL_SECONDS)
    )
    warning: str | None = None

    if not served_from_cache:
        try:
            entry = client.resolve(ticker)
            if entry is None:
                raise _Problem(
                    404,
                    {
                        "detail": f"Ticker introuvable : {ticker}. Donnees SEC EDGAR uniquement.",
                        "suggestions": client.suggest(ticker),
                    },
                )
            raw = client.submissions(entry["cik"])
        except SecError as exc:
            if cached is None:
                raise _Problem(502, {"detail": str(exc)}) from exc
            served_from_cache = True
            warning = f"Cache local utilise. {exc}"
        else:
            company = parse_company(raw)
            company["ticker"] = entry["ticker"]
            db.save_company(company, parse_filings(raw), datetime.now(timezone.utc))
            cached = db.get_company(entry["ticker"])

    if cached is None:
        raise _Problem(404, {"detail": "Aucune donnee stockee."})
    return cached, served_from_cache, warning


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "source": "SEC EDGAR",
        "contact_configured": bool(config.SEC_CONTACT_EMAIL),
    }


@app.get("/api/company/{ticker}")
def get_company(
    ticker: str,
    refresh: bool = False,
    limit: int = config.FILINGS_DEFAULT_LIMIT,
    as_of: str | None = None,
    db: Database = Depends(get_db),
    client: SecClient = Depends(get_sec_client),
) -> Any:
    """Fiche societe + derniers depots. Chaque depot garde son available_at."""
    try:
        cleaned = _clean_ticker(ticker)
        as_of_at = _parse_as_of(as_of)
        limit = max(1, min(limit, 100))
        cached, served_from_cache, warning = _ensure_company(cleaned, db, client, refresh)
    except _Problem as problem:
        return problem.response

    cik = cached["cik"]
    all_filings = db.get_filings(cik, limit=limit, as_of=as_of_at)
    key_filings = db.get_filings(cik, limit=limit, forms=config.KEY_FORMS, as_of=as_of_at)

    meta = {
        "source": "SEC EDGAR",
        "cached": served_from_cache,
        "fetched_at": _iso(cached.get("fetched_at")),
        "contact_configured": bool(config.SEC_CONTACT_EMAIL),
        "total_recent": db.count_filings(cik, as_of=as_of_at),
        "limit": limit,
        "as_of": _iso(as_of_at),
    }
    if warning:
        meta["warning"] = warning

    return {
        "company": _serialize_company(cached),
        "filings": [serialize_filing(filing) for filing in all_filings],
        "key_filings": [serialize_filing(filing) for filing in key_filings],
        "meta": meta,
    }


@app.get("/api/companies")
def get_companies(
    q: str = "",
    limit: int = 200,
    client: SecClient = Depends(get_sec_client),
) -> Any:
    """Liste des societes consultables : ticker, nom, CIK. Recherche par ticker ou par nom."""
    limit = max(1, min(limit, 500))
    needle = q.strip().upper()
    try:
        mapping = client.ticker_map()
    except SecError as exc:
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    items = sorted(mapping.values(), key=lambda item: item["ticker"])
    if needle:
        matched = [
            item
            for item in items
            if needle in item["ticker"] or needle in item["name"].upper()
        ]

        def rank(item: dict[str, str]) -> int:
            ticker = item["ticker"]
            if ticker == needle:
                return 0
            if ticker.startswith(needle):
                return 1
            return 2

        matched.sort(key=lambda item: (rank(item), item["ticker"]))
    else:
        matched = items

    return {
        "companies": matched[:limit],
        "total": len(items),
        "matched": len(matched),
        "query": q,
        "meta": {"source": "SEC EDGAR (company_tickers.json)"},
    }


@app.get("/api/finances/{ticker}")
def get_finances(
    ticker: str,
    refresh: bool = False,
    as_of: str | None = None,
    db: Database = Depends(get_db),
    client: SecClient = Depends(get_sec_client),
) -> Any:
    """Chiffres annuels et trimestriels XBRL. Un available_at sur chaque chiffre."""
    try:
        cleaned = _clean_ticker(ticker)
        as_of_at = _parse_as_of(as_of)
        cached, served_from_cache, warning = _ensure_company(cleaned, db, client, refresh)
    except _Problem as problem:
        return problem.response

    cik = cached["cik"]
    try:
        raw = client.companyfacts(cik, refresh=refresh)
    except SecError as exc:
        return JSONResponse(status_code=502, content={"detail": str(exc)})

    availability = db.filing_availability(cik)
    facts = parse_companyfacts(raw, availability)

    meta: dict[str, Any] = {
        "source": "SEC XBRL (companyfacts)",
        "cached": served_from_cache,
        "contact_configured": bool(config.SEC_CONTACT_EMAIL),
        "as_of": _iso(as_of_at),
        "metrics": metric_catalog(),
        "filings_known": len(availability),
    }
    if warning:
        meta["warning"] = warning

    return {
        "company": {
            "cik": cik,
            "ticker": cached.get("ticker") or cleaned,
            "name": cached.get("name") or "",
            "fiscal_year_end": cached.get("fiscal_year_end") or "",
        },
        "annual": build_periods(
            facts, horizon="annual", limit=config.ANNUAL_PERIODS, as_of=as_of_at
        ),
        "quarterly": build_periods(
            facts, horizon="quarterly", limit=config.QUARTERLY_PERIODS, as_of=as_of_at
        ),
        "meta": meta,
    }


@app.get("/api/macro/gdp")
def get_macro(
    countries: str | None = None,
    refresh: bool = False,
    service: MacroService = Depends(get_macro_service),
) -> Any:
    """PIB et croissance des pays choisis, plus leurs principales entreprises."""
    codes = [code for code in (countries or "").split(",") if code.strip()]
    try:
        return service.payload(codes, refresh=refresh)
    except UnknownCountryError as exc:
        return JSONResponse(status_code=400, content={"detail": str(exc)})
    except SourceError as exc:
        return JSONResponse(status_code=502, content={"detail": str(exc)})


@app.get("/api/markets")
def get_markets(
    refresh: bool = False,
    service: MarketsService = Depends(get_markets_service),
) -> Any:
    """Indices, taux de change, Brent, WTI et or. Derniere valeur et historique."""
    try:
        return service.payload(refresh=refresh)
    except SourceError as exc:
        return JSONResponse(status_code=502, content={"detail": str(exc)})


if config.FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=config.FRONTEND_DIST, html=True), name="frontend")
