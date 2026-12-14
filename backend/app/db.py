"""Stockage DuckDB local : un seul fichier, societes et depots."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    cik VARCHAR PRIMARY KEY,
    ticker VARCHAR,
    name VARCHAR,
    sic VARCHAR,
    sic_description VARCHAR,
    state_of_incorporation VARCHAR,
    fiscal_year_end VARCHAR,
    category VARCHAR,
    entity_type VARCHAR,
    exchanges VARCHAR,
    website VARCHAR,
    former_names VARCHAR,
    business_city VARCHAR,
    business_state VARCHAR,
    fetched_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS market_snapshots (
    symbol VARCHAR,
    observed_at TIMESTAMPTZ,
    price DOUBLE,
    PRIMARY KEY (symbol, observed_at)
);

CREATE TABLE IF NOT EXISTS filings (
    cik VARCHAR,
    accession_number VARCHAR,
    form VARCHAR,
    filing_date VARCHAR,
    report_date VARCHAR,
    available_at TIMESTAMPTZ,
    available_at_source VARCHAR,
    primary_document VARCHAR,
    primary_doc_description VARCHAR,
    items VARCHAR,
    url VARCHAR,
    index_url VARCHAR,
    PRIMARY KEY (cik, accession_number)
);
"""

COMPANY_FIELDS = (
    "cik",
    "ticker",
    "name",
    "sic",
    "sic_description",
    "state_of_incorporation",
    "fiscal_year_end",
    "category",
    "entity_type",
    "exchanges",
    "website",
    "former_names",
    "business_city",
    "business_state",
)

FILING_FIELDS = (
    "cik",
    "accession_number",
    "form",
    "filing_date",
    "report_date",
    "available_at",
    "available_at_source",
    "primary_document",
    "primary_doc_description",
    "items",
    "url",
    "index_url",
)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


class Database:
    """Acces au fichier DuckDB. Une connexion par operation, ecritures verrouillees."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.Lock()
        with self._connect() as con:
            con.execute(SCHEMA)

    def _connect(self):
        return duckdb.connect(str(self.path))

    def save_company(self, company: dict[str, Any], filings: list[dict[str, Any]], fetched_at: datetime) -> None:
        company_row = [company.get(field) for field in COMPANY_FIELDS] + [fetched_at]
        filing_rows = [
            [filing.get(field) for field in FILING_FIELDS] for filing in filings
        ]
        placeholders = ", ".join("?" for _ in range(len(COMPANY_FIELDS) + 1))
        with self._write_lock:
            con = self._connect()
            try:
                con.execute("BEGIN TRANSACTION")
                # INSERT OR REPLACE : DuckDB refuse un DELETE puis INSERT de la meme
                # cle primaire dans une seule transaction.
                con.execute(
                    f"INSERT OR REPLACE INTO companies ({', '.join(COMPANY_FIELDS)}, fetched_at) "
                    f"VALUES ({placeholders})",
                    company_row,
                )
                if filing_rows:
                    file_placeholders = ", ".join("?" for _ in FILING_FIELDS)
                    con.executemany(
                        f"INSERT OR REPLACE INTO filings ({', '.join(FILING_FIELDS)}) "
                        f"VALUES ({file_placeholders})",
                        filing_rows,
                    )
                con.execute("COMMIT")
            except Exception:
                con.execute("ROLLBACK")
                raise
            finally:
                con.close()

    def get_company(self, ticker: str) -> dict[str, Any] | None:
        con = self._connect()
        try:
            row = con.execute(
                f"SELECT {', '.join(COMPANY_FIELDS)}, fetched_at FROM companies WHERE upper(ticker) = ? "
                "ORDER BY fetched_at DESC LIMIT 1",
                [ticker.strip().upper()],
            ).fetchone()
        finally:
            con.close()
        if row is None:
            return None
        company = dict(zip(COMPANY_FIELDS, row[:-1]))
        company["fetched_at"] = row[-1]
        return company

    def get_filings(
        self,
        cik: str,
        limit: int = 8,
        forms: tuple[str, ...] | None = None,
        as_of: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Depots visibles. Avec as_of, on cache tout ce qui n'etait pas encore publie."""
        query = f"SELECT {', '.join(FILING_FIELDS)} FROM filings WHERE cik = ?"
        params: list[Any] = [cik]
        if forms:
            query += f" AND form IN ({', '.join('?' for _ in forms)})"
            params.extend(forms)
        if as_of is not None:
            query += " AND available_at IS NOT NULL AND available_at <= ?"
            params.append(as_of)
        query += " ORDER BY available_at DESC NULLS LAST, filing_date DESC LIMIT ?"
        params.append(limit)
        con = self._connect()
        try:
            rows = con.execute(query, params).fetchall()
        finally:
            con.close()
        return [dict(zip(FILING_FIELDS, row)) for row in rows]

    def count_filings(self, cik: str, as_of: datetime | None = None) -> int:
        query = "SELECT count(*) FROM filings WHERE cik = ?"
        params: list[Any] = [cik]
        if as_of is not None:
            query += " AND available_at IS NOT NULL AND available_at <= ?"
            params.append(as_of)
        con = self._connect()
        try:
            row = con.execute(query, params).fetchone()
        finally:
            con.close()
        return int(row[0]) if row else 0

    def filing_availability(self, cik: str) -> dict[str, tuple[datetime, str]]:
        """Table accession number -> (available_at, source) pour les chiffres XBRL."""
        con = self._connect()
        try:
            rows = con.execute(
                "SELECT accession_number, available_at, available_at_source FROM filings "
                "WHERE cik = ? AND available_at IS NOT NULL",
                [cik],
            ).fetchall()
        finally:
            con.close()
        return {
            str(accn): (stamp, str(source or "acceptance"))
            for accn, stamp, source in rows
            if stamp is not None
        }

    def save_market_snapshot(
        self, symbol: str, observed_at: datetime, price: float
    ) -> None:
        """Un point par heure : assez pour une courbe, la table reste petite."""
        if observed_at.tzinfo is None:
            observed_at = observed_at.replace(tzinfo=timezone.utc)
        hour = observed_at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
        with self._write_lock:
            con = self._connect()
            try:
                con.execute(
                    "INSERT OR REPLACE INTO market_snapshots (symbol, observed_at, price) "
                    "VALUES (?, ?, ?)",
                    [symbol, hour, float(price)],
                )
            finally:
                con.close()

    def market_snapshots(self, symbol: str, limit: int = 500) -> list[tuple[datetime, float]]:
        """Derniers points d'un symbole, du plus ancien au plus recent."""
        con = self._connect()
        try:
            rows = con.execute(
                "SELECT observed_at, price FROM market_snapshots WHERE symbol = ? "
                "ORDER BY observed_at DESC LIMIT ?",
                [symbol, limit],
            ).fetchall()
        finally:
            con.close()
        return [(moment, float(price)) for moment, price in reversed(rows)]

    def is_fresh(self, company: dict[str, Any], ttl_seconds: int) -> bool:
        fetched_at = company.get("fetched_at")
        if not isinstance(fetched_at, datetime):
            return False
        if fetched_at.tzinfo is None:
            fetched_at = fetched_at.replace(tzinfo=timezone.utc)
        age = (datetime.now(timezone.utc) - fetched_at).total_seconds()
        return age < ttl_seconds


def serialize_filing(filing: dict[str, Any]) -> dict[str, Any]:
    """Rend un depot lisible par le JSON de l'API."""
    return {
        "accession_number": filing.get("accession_number"),
        "form": filing.get("form"),
        "filing_date": filing.get("filing_date"),
        "report_date": filing.get("report_date") or None,
        "available_at": _iso(filing.get("available_at")),
        "available_at_source": filing.get("available_at_source"),
        "primary_document": filing.get("primary_document"),
        "primary_doc_description": filing.get("primary_doc_description"),
        "items": filing.get("items") or None,
        "url": filing.get("url"),
        "index_url": filing.get("index_url"),
    }
