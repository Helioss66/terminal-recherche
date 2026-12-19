"""Configuration du terminal. Tout vient de l'environnement (.env)."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

APP_NAME = "Terminal de recherche"

DATA_DIR = Path(os.environ.get("DATA_DIR") or BASE_DIR / "data")
DB_PATH = Path(os.environ.get("DB_PATH") or DATA_DIR / "terminal.duckdb")

SEC_CONTACT_EMAIL = (os.environ.get("SEC_CONTACT_EMAIL") or "").strip()

# La SEC exige un User-Agent qui identifie l'application et un contact.
USER_AGENT = (
    f"{APP_NAME} (contact: {SEC_CONTACT_EMAIL})"
    if SEC_CONTACT_EMAIL
    else f"{APP_NAME} (contact non configure)"
)

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SEC_SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
SEC_COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

# La SEC limite a 10 requetes par seconde. On reste a environ 6.
MIN_REQUEST_INTERVAL_SECONDS = 0.16
TICKERS_CACHE_SECONDS = 24 * 3600
COMPANYFACTS_CACHE_SECONDS = 12 * 3600
COMPANY_CACHE_TTL_SECONDS = int(os.environ.get("COMPANY_CACHE_TTL_SECONDS") or 3600)

FILINGS_DEFAULT_LIMIT = 8
ANNUAL_PERIODS = 5
QUARTERLY_PERIODS = 8

# Ecran 3 : PIB des pays (Banque mondiale) et entreprises principales.
WORLD_BANK_URL = "https://api.worldbank.org/v2/country/{countries}/indicator/{indicator}"
MACRO_CACHE_SECONDS = 12 * 3600
MACRO_YEARS = 15
MACRO_DEFAULT_COUNTRIES = ("USA", "CHN", "DEU", "FRA")

# Ecran 4 : indices, changes, petrole et or.
FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
CNBC_QUOTE_URL = "https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol"
CNBC_CHART_URL = "https://ts-api.cnbc.com/harmony/app/charts/6M.json"
GOLD_PRICE_URL = "https://api.gold-api.com/price/XAU"
# Historique quotidien de l'or : contrat a terme COMEX chez Yahoo Finance, puis
# jeton adosse a l'or (PAXG) chez Kraken si Yahoo refuse la connexion.
GOLD_HISTORY_URL = "https://query1.finance.yahoo.com/v8/finance/chart/GC%3DF"
GOLD_HISTORY_BACKUP_URL = "https://api.kraken.com/0/public/OHLC"
GOLD_HISTORY_CACHE_SECONDS = 6 * 3600
MARKET_CACHE_SECONDS = int(os.environ.get("MARKET_CACHE_SECONDS") or 900)
MARKET_HISTORY_DAYS = 180

# Formulaires qui interessent un investisseur particulier.
KEY_FORMS = (
    "10-K",
    "10-K/A",
    "10-Q",
    "10-Q/A",
    "8-K",
    "8-K/A",
    "20-F",
    "40-F",
    "6-K",
    "DEF 14A",
    "S-1",
    "S-1/A",
    "424B4",
    "SC 13D",
    "SC 13G",
)

# Chiffres de l'ecran 2. Le premier tag present dans les donnees gagne.
FINANCIAL_METRICS = (
    {
        "key": "revenue",
        "label": "Chiffre d'affaires",
        "kind": "duration",
        "units": ("USD",),
        "tags": (
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "RevenueFromContractWithCustomerIncludingAssessedTax",
            "Revenues",
            "SalesRevenueNet",
        ),
    },
    {
        "key": "revenue_growth",
        "label": "Croissance du CA",
        "kind": "duration",
        "units": ("%",),
        "tags": (),
        "computed": True,
    },
    {
        "key": "gross_profit",
        "label": "Benefice brut",
        "kind": "duration",
        "units": ("USD",),
        "tags": ("GrossProfit",),
    },
    {
        "key": "gross_margin",
        "label": "Taux de marge brute",
        "kind": "duration",
        "units": ("%",),
        "tags": (),
        "computed": True,
    },
    {
        "key": "operating_income",
        "label": "Resultat operationnel",
        "kind": "duration",
        "units": ("USD",),
        "tags": ("OperatingIncomeLoss",),
    },
    {
        "key": "operating_margin",
        "label": "Taux de marge operationnelle",
        "kind": "duration",
        "units": ("%",),
        "tags": (),
        "computed": True,
    },
    {
        "key": "net_income",
        "label": "Resultat net",
        "kind": "duration",
        "units": ("USD",),
        "tags": ("NetIncomeLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"),
    },
    {
        "key": "net_margin",
        "label": "Taux de marge nette",
        "kind": "duration",
        "units": ("%",),
        "tags": (),
        "computed": True,
    },
    {
        "key": "eps_diluted",
        "label": "BPA dilue",
        "kind": "duration",
        "units": ("USD/shares",),
        "tags": ("EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted"),
    },
    {
        "key": "operating_cash_flow",
        "label": "Flux de tresorerie d'exploitation",
        "kind": "duration",
        "units": ("USD",),
        "tags": (
            "NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
        ),
    },
    {
        "key": "capex",
        "label": "Investissements (capex)",
        "kind": "duration",
        "units": ("USD",),
        "tags": ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"),
    },
    {
        "key": "free_cash_flow",
        "label": "Tresorerie libre (FCF)",
        "kind": "duration",
        "units": ("USD",),
        "tags": (),
        "computed": True,
    },
    {
        "key": "assets",
        "label": "Total actif",
        "kind": "instant",
        "units": ("USD",),
        "tags": ("Assets",),
    },
    {
        "key": "liabilities",
        "label": "Total passif",
        "kind": "instant",
        "units": ("USD",),
        "tags": ("Liabilities",),
    },
    {
        "key": "equity",
        "label": "Capitaux propres",
        "kind": "instant",
        "units": ("USD",),
        "tags": (
            "StockholdersEquity",
            "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
        ),
    },
    {
        "key": "cash",
        "label": "Tresorerie",
        "kind": "instant",
        "units": ("USD",),
        "tags": ("CashAndCashEquivalentsAtCarryingValue",),
    },
)

PORT = int(os.environ.get("PORT") or 3000)
FRONTEND_DIST = BASE_DIR / "frontend" / "dist"
