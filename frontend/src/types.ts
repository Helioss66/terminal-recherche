export interface Filing {
  accession_number: string;
  form: string;
  filing_date: string;
  report_date: string | null;
  available_at: string | null;
  available_at_source: string;
  primary_document: string;
  primary_doc_description: string;
  items: string | null;
  url: string;
  index_url: string;
}

export interface Company {
  cik: string;
  ticker: string;
  name: string;
  sic: string;
  sic_description: string;
  state_of_incorporation: string;
  fiscal_year_end: string;
  category: string;
  entity_type: string;
  exchanges: string;
  website: string;
  former_names: string;
  business_city: string;
  business_state: string;
}

export interface Meta {
  source: string;
  cached: boolean;
  fetched_at: string | null;
  contact_configured: boolean;
  total_recent: number;
  limit: number;
  as_of: string | null;
  warning?: string;
}

export interface CompanyResponse {
  company: Company;
  filings: Filing[];
  key_filings: Filing[];
  meta: Meta;
}

export interface Suggestion {
  cik: string;
  ticker: string;
  name: string;
}

export interface FinanceValue {
  value: number;
  unit: string;
  available_at: string;
  available_at_source: string;
  form: string;
  accession_number: string;
  computed: boolean;
}

export interface FinancePeriod {
  period_end: string;
  days: number;
  available_at: string;
  values: Record<string, FinanceValue>;
}

export interface FinanceMetric {
  key: string;
  label: string;
  unit: string;
  kind: string;
  computed: boolean;
}

export interface FinancesMeta {
  source: string;
  cached: boolean;
  contact_configured: boolean;
  as_of: string | null;
  metrics: FinanceMetric[];
  filings_known: number;
  warning?: string;
}

export interface FinancesResponse {
  company: {
    cik: string;
    ticker: string;
    name: string;
    fiscal_year_end: string;
  };
  annual: FinancePeriod[];
  quarterly: FinancePeriod[];
  meta: FinancesMeta;
}

export interface CompanyListItem {
  ticker: string;
  name: string;
  cik: string;
}

export interface CompaniesResponse {
  companies: CompanyListItem[];
  total: number;
  matched: number;
  query: string;
  meta: { source: string };
}

export interface GdpPoint {
  year: number;
  value: number;
}

export interface CompanyRef {
  name: string;
  ticker: string;
  ticker_us: string | null;
}

export interface GdpCountry {
  code: string;
  name: string;
  companies: CompanyRef[];
  gdp: GdpPoint[];
  growth: GdpPoint[];
}

export interface MacroResponse {
  countries: GdpCountry[];
  meta: {
    source: string;
    indicators: { gdp: string; growth: string };
    catalog: { code: string; name: string }[];
    default: string[];
    years: number;
    period: [number, number];
    last_updated: string | null;
    warning?: string;
  };
}

export interface MarketPoint {
  date: string;
  value: number;
}

export interface MarketItem {
  symbol: string;
  label: string;
  group: string;
  unit: string;
  decimals: number;
  value: number | null;
  date: string | null;
  change: number | null;
  change_pct: number | null;
  points: MarketPoint[];
  source: string;
}

export interface MarketsResponse {
  items: MarketItem[];
  meta: {
    source: string;
    groups: { key: string; label: string }[];
    fetched_at: string;
    history_days: number;
    warning?: string;
  };
}
