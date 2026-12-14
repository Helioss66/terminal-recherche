"""Client SEC EDGAR : lecture seule, limite de debit, cache sur disque."""

from __future__ import annotations

import json
import threading
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from . import config


class SecError(Exception):
    """Erreur lisible quand la SEC refuse ou ne repond pas."""


def _parse_available_at(value: str | None, filing_date: str | None) -> tuple[datetime | None, str]:
    """Heure de publication. On garde la source pour rester honnete.

    - acceptanceDateTime : heure exacte acceptee par la SEC.
    - Sinon : fin de journee de filingDate, marquee comme estimation.
    """
    raw = (value or "").strip()
    if raw:
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            parsed = None
        if parsed is not None:
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc), "acceptance"
    raw_date = (filing_date or "").strip()
    if raw_date:
        try:
            day = date.fromisoformat(raw_date)
        except ValueError:
            return None, "unknown"
        stamp = datetime(day.year, day.month, day.day, 23, 59, 59, tzinfo=timezone.utc)
        return stamp, "filing_date_fallback"
    return None, "unknown"


def parse_company(raw: dict[str, Any]) -> dict[str, Any]:
    """Transforme la reponse /submissions en fiche societe."""
    addresses = raw.get("addresses") or {}
    business = addresses.get("business") or {}
    tickers = raw.get("tickers") or []
    former_names = ", ".join(
        item.get("name", "") for item in (raw.get("formerNames") or []) if item.get("name")
    )
    return {
        "cik": str(raw.get("cik") or "").zfill(10),
        "ticker": (tickers[0] if tickers else "") or "",
        "name": raw.get("name") or "",
        "sic": raw.get("sic") or "",
        "sic_description": raw.get("sicDescription") or "",
        "state_of_incorporation": (
            raw.get("stateOfIncorporationDescription")
            or raw.get("stateOfIncorporation")
            or ""
        ),
        "fiscal_year_end": raw.get("fiscalYearEnd") or "",
        "category": raw.get("category") or "",
        "entity_type": raw.get("entityType") or "",
        "exchanges": ", ".join(raw.get("exchanges") or []),
        "website": raw.get("website") or raw.get("investorWebsite") or "",
        "former_names": former_names,
        "business_city": business.get("city") or "",
        "business_state": business.get("stateOrCountry") or "",
    }


def _filing_urls(cik: str, accession: str, primary_document: str) -> tuple[str, str]:
    cik_int = str(int(cik)) if cik.isdigit() else cik
    accession_no_dash = accession.replace("-", "")
    base = f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accession_no_dash}"
    doc = f"{base}/{primary_document}" if primary_document else f"{base}/"
    index = f"{base}/{accession}-index.htm"
    return doc, index


def parse_filings(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Lit le bloc 'recent' et renvoie les depots, du plus recent au plus ancien."""
    recent = (raw.get("filings") or {}).get("recent") or {}
    accessions = recent.get("accessionNumber") or []
    cik = str(raw.get("cik") or "").zfill(10)

    def column(name: str) -> list[str]:
        values = recent.get(name) or []
        if len(values) < len(accessions):
            values = list(values) + [""] * (len(accessions) - len(values))
        return values

    forms = column("form")
    filing_dates = column("filingDate")
    report_dates = column("reportDate")
    acceptance = column("acceptanceDateTime")
    primary_docs = column("primaryDocument")
    descriptions = column("primaryDocDescription")
    items = column("items")

    filings: list[dict[str, Any]] = []
    for i, accession in enumerate(accessions):
        if not accession:
            continue
        available_at, source = _parse_available_at(acceptance[i], filing_dates[i])
        doc_url, index_url = _filing_urls(cik, accession, primary_docs[i])
        filings.append(
            {
                "accession_number": accession,
                "cik": cik,
                "form": forms[i] or "",
                "filing_date": filing_dates[i] or "",
                "report_date": report_dates[i] or "",
                "available_at": available_at,
                "available_at_source": source,
                "primary_document": primary_docs[i] or "",
                "primary_doc_description": descriptions[i] or "",
                "items": items[i] or "",
                "url": doc_url,
                "index_url": index_url,
            }
        )

    filings.sort(
        key=lambda f: (f["available_at"] or datetime.min.replace(tzinfo=timezone.utc)),
        reverse=True,
    )
    return filings


class SecClient:
    """Appels SEC limites et mis en cache."""

    def __init__(
        self,
        user_agent: str | None = None,
        *,
        data_dir: Path | None = None,
        min_interval: float = config.MIN_REQUEST_INTERVAL_SECONDS,
        timeout: float = 20.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.user_agent = user_agent or config.USER_AGENT
        self.data_dir = Path(data_dir or config.DATA_DIR)
        self.min_interval = min_interval
        self._lock = threading.Lock()
        self._last_call = 0.0
        self._tickers: dict[str, dict[str, str]] | None = None
        self._facts: dict[str, dict[str, Any]] = {}
        self._http = httpx.Client(
            timeout=timeout,
            transport=transport,
            headers={
                "User-Agent": self.user_agent,
                "Accept": "application/json",
                "Accept-Encoding": "gzip, deflate",
            },
        )

    def close(self) -> None:
        self._http.close()

    def _throttle(self) -> None:
        with self._lock:
            elapsed = time.monotonic() - self._last_call
            if elapsed < self.min_interval:
                time.sleep(self.min_interval - elapsed)
            self._last_call = time.monotonic()

    def _get_json(self, url: str) -> Any:
        self._throttle()
        last_status = None
        for attempt in range(3):
            try:
                response = self._http.get(url)
            except httpx.HTTPError as exc:
                last_status = str(exc)
                time.sleep(1.0 * (attempt + 1))
                continue
            if response.status_code == 200:
                return response.json()
            last_status = response.status_code
            if response.status_code in (403, 429, 503) and attempt < 2:
                time.sleep(1.5 * (attempt + 1))
                continue
            break
        raise SecError(
            f"La SEC a refuse la connexion ({last_status}). "
            "Verifie ton email SEC_CONTACT_EMAIL et reessaie plus tard."
        )

    def ticker_map(self) -> dict[str, dict[str, str]]:
        """Table ticker -> CIK. Cache disque de 24 h."""
        if self._tickers is not None:
            return self._tickers
        path = self.data_dir / "company_tickers.json"
        raw: dict[str, Any] | None = None
        if path.exists() and (time.time() - path.stat().st_mtime) < config.TICKERS_CACHE_SECONDS:
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                raw = None
        if raw is None:
            raw = self._get_json(config.SEC_TICKERS_URL)
            self.data_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(raw), encoding="utf-8")

        mapping: dict[str, dict[str, str]] = {}
        for row in raw.values():
            ticker = str(row.get("ticker") or "").upper()
            if not ticker:
                continue
            mapping[ticker] = {
                "cik": str(row.get("cik_str") or "").zfill(10),
                "ticker": ticker,
                "name": str(row.get("title") or ""),
            }
        self._tickers = mapping
        return mapping

    def resolve(self, ticker: str) -> dict[str, str] | None:
        return self.ticker_map().get(ticker.strip().upper())

    def suggest(self, ticker: str, limit: int = 5) -> list[dict[str, str]]:
        """Propositions proches, pour une saisie fautive."""
        needle = ticker.strip().upper()
        if not needle:
            return []
        starts = [v for k, v in self.ticker_map().items() if k.startswith(needle)]
        contains = [v for k, v in self.ticker_map().items() if needle in k and not k.startswith(needle)]
        return (starts + contains)[:limit]

    def companyfacts(self, cik: str, refresh: bool = False) -> dict[str, Any]:
        """Chiffres XBRL d'une societe. Cache disque de 12 h."""
        key = str(cik).zfill(10)
        if not refresh and key in self._facts:
            return self._facts[key]

        path = self.data_dir / f"companyfacts_{key}.json"
        if not refresh and path.exists() and (
            time.time() - path.stat().st_mtime
        ) < config.COMPANYFACTS_CACHE_SECONDS:
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                raw = None
            if raw is not None:
                self._facts[key] = raw
                return raw

        raw = self._get_json(config.SEC_COMPANYFACTS_URL.format(cik=key))
        self.data_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(raw), encoding="utf-8")
        self._facts[key] = raw
        return raw

    def submissions(self, cik: str) -> dict[str, Any]:
        return self._get_json(config.SEC_SUBMISSIONS_URL.format(cik=cik))
