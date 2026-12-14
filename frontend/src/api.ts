import type {
  CompaniesResponse,
  CompanyResponse,
  FinancesResponse,
  MacroResponse,
  MarketsResponse,
  Suggestion,
} from "./types";

export class ApiError extends Error {
  status: number;
  suggestions: Suggestion[];

  constructor(message: string, status: number, suggestions: Suggestion[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.suggestions = suggestions;
  }
}

export interface QueryOptions {
  refresh?: boolean;
  asOf?: string | null;
}

function buildUrl(path: string, options: QueryOptions): string {
  const params = new URLSearchParams();
  if (options.refresh) {
    params.set("refresh", "true");
  }
  if (options.asOf) {
    params.set("as_of", options.asOf);
  }
  const query = params.toString();
  return `${path}${query ? `?${query}` : ""}`;
}

async function readJson<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) {
    let detail = `Erreur ${response.status}`;
    let suggestions: Suggestion[] = [];
    try {
      const body = await response.json();
      if (typeof body.detail === "string") {
        detail = body.detail;
      }
      if (Array.isArray(body.suggestions)) {
        suggestions = body.suggestions as Suggestion[];
      }
    } catch {
      // Le corps n'est pas du JSON : on garde le message par defaut.
    }
    throw new ApiError(detail, response.status, suggestions);
  }
  return (await response.json()) as T;
}

export function fetchCompany(ticker: string, options: QueryOptions = {}): Promise<CompanyResponse> {
  return readJson<CompanyResponse>(
    buildUrl(`/api/company/${encodeURIComponent(ticker)}`, options),
  );
}

export function fetchCompanies(query: string, limit = 200): Promise<CompaniesResponse> {
  const params = new URLSearchParams();
  if (query.trim()) {
    params.set("q", query.trim());
  }
  params.set("limit", String(limit));
  return readJson<CompaniesResponse>(`/api/companies?${params.toString()}`);
}

export function fetchFinances(ticker: string, options: QueryOptions = {}): Promise<FinancesResponse> {
  return readJson<FinancesResponse>(
    buildUrl(`/api/finances/${encodeURIComponent(ticker)}`, options),
  );
}

export function fetchMacro(
  countries: string[] | null,
  options: { refresh?: boolean } = {},
): Promise<MacroResponse> {
  const params = new URLSearchParams();
  if (countries && countries.length > 0) {
    params.set("countries", countries.join(","));
  }
  if (options.refresh) {
    params.set("refresh", "true");
  }
  const query = params.toString();
  return readJson<MacroResponse>(`/api/macro/gdp${query ? `?${query}` : ""}`);
}

export function fetchMarkets(options: { refresh?: boolean } = {}): Promise<MarketsResponse> {
  return readJson<MarketsResponse>(`/api/markets${options.refresh ? "?refresh=true" : ""}`);
}
