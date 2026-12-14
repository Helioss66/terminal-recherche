import { useEffect, useState } from "react";

import { fetchCompanies } from "./api";
import type { CompanyListItem } from "./types";

const POPULAR = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "JPM"];

export default function CompaniesScreen({
  onOpenCompany,
}: {
  onOpenCompany: (ticker: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<CompanyListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [matched, setMatched] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    const timer = window.setTimeout(() => {
      fetchCompanies(query)
        .then((payload) => {
          if (!alive) {
            return;
          }
          setItems(payload.companies);
          setTotal(payload.total);
          setMatched(payload.matched);
          setError(null);
        })
        .catch((caught: unknown) => {
          if (!alive) {
            return;
          }
          setError(caught instanceof Error ? caught.message : "Liste indisponible.");
        })
        .finally(() => {
          if (alive) {
            setLoading(false);
          }
        });
    }, 250);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [query]);

  return (
    <section className="panel companies-panel">
      <div className="panel-head">
        <h3>Entreprises consultables</h3>
        <span className="chip">
          {loading ? "chargement" : `${matched} resultat${matched > 1 ? "s" : ""}`}
        </span>
      </div>

      <div className="dir-search">
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Ticker ou nom : NVDA, Apple…"
          autoComplete="off"
          aria-label="Chercher une entreprise"
        />
        {query ? (
          <button type="button" className="refresh" onClick={() => setQuery("")}>
            Effacer
          </button>
        ) : null}
      </div>

      <div className="examples">
        {POPULAR.map((ticker) => (
          <button key={ticker} type="button" className="example" onClick={() => onOpenCompany(ticker)}>
            {ticker}
          </button>
        ))}
      </div>

      {error ? (
        <div className="banner banner-error">
          <p>{error}</p>
        </div>
      ) : null}

      {items.length === 0 && !loading && !error ? (
        <p className="empty-row">Aucune entreprise pour cette recherche.</p>
      ) : (
        <div className="table-wrap">
          <table className="dir-table">
            <thead>
              <tr>
                <th>Ticker</th>
                <th>Entreprise</th>
                <th>CIK</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr
                  key={`${item.ticker}-${item.cik}`}
                  className="dir-row"
                  onClick={() => onOpenCompany(item.ticker)}
                  title={`Ouvrir la fiche ${item.name} dans l'ecran 1`}
                >
                  <td className="mono dir-ticker">{item.ticker}</td>
                  <td>{item.name}</td>
                  <td className="mono muted-cell">{item.cik}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <p className="footnote">
        Liste tiree du fichier officiel de la SEC (company_tickers.json) : {total.toLocaleString("fr-FR")}{" "}
        societes. Clique une ligne pour ouvrir sa fiche dans l'ecran 1. Taper un ticker dans la
        barre du haut marche aussi.
      </p>
    </section>
  );
}
