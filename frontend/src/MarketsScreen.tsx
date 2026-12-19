import { useEffect, useState } from "react";

import { ApiError, fetchMarkets } from "./api";
import type { MarketItem, MarketPoint, MarketsResponse } from "./types";

const DAY_FORMAT = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

const STAMP_FORMAT = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "UTC",
});

function formatDate(value: string | null): string {
  if (!value) {
    return "—";
  }
  const parsed = new Date(value.length <= 10 ? `${value}T00:00:00Z` : value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return value.length <= 10 ? DAY_FORMAT.format(parsed) : `${STAMP_FORMAT.format(parsed)} UTC`;
}

function unitLabel(item: MarketItem): string {
  if (item.unit === "points") return "points";
  if (item.unit === "ratio") return "ratio";
  if (item.unit === "USD/baril") return "$ / baril";
  if (item.unit === "USD/once") return "$ / once";
  return item.unit;
}

function formatValue(item: MarketItem): string {
  if (item.value === null) {
    return "—";
  }
  const text = item.value.toLocaleString("fr-FR", {
    minimumFractionDigits: item.decimals,
    maximumFractionDigits: item.decimals,
  });
  return item.unit.startsWith("USD/") ? `${text} $` : text;
}

function Sparkline({ points, up }: { points: MarketPoint[]; up: boolean }) {
  const values = points.map((point) => point.value);
  if (values.length < 2) {
    return <div className="spark-empty">Historique en cours</div>;
  }
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const width = 180;
  const height = 40;
  const path = values
    .map((value, index) => {
      const x = (index / (values.length - 1)) * width;
      const y = height - 3 - ((value - min) / span) * (height - 6);
      return `${index === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="spark" aria-hidden="true">
      <path d={path} fill="none" className={up ? "spark-up" : "spark-down"} strokeWidth={1.6} />
    </svg>
  );
}

function MarketCard({ item }: { item: MarketItem }) {
  const pct = item.change_pct;
  const up = (pct ?? 0) >= 0;
  return (
    <article className="market-card">
      <header className="market-head">
        <span className="market-label">{item.label}</span>
        <span className="market-unit">{unitLabel(item)}</span>
      </header>
      <div className="market-value">{formatValue(item)}</div>
      <div className={pct === null ? "market-change flat" : up ? "market-change up" : "market-change down"}>
        {pct === null
          ? "Variation : pas encore de point precedent"
          : `${up ? "+" : ""}${pct.toLocaleString("fr-FR", {
              minimumFractionDigits: 2,
              maximumFractionDigits: 2,
            })} % sur la derniere seance`}
      </div>
      <Sparkline points={item.points} up={up} />
      <footer className="market-foot">
        {formatDate(item.date)} · {item.source}
      </footer>
    </article>
  );
}

export default function MarketsScreen() {
  const [data, setData] = useState<MarketsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load(refresh = false): Promise<void> {
    setLoading(true);
    setError(null);
    try {
      setData(await fetchMarkets({ refresh }));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Les sources de marche ne repondent pas.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // Un seul chargement a l'ouverture de l'ecran.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h3>Marches</h3>
          <p className="panel-sub">Indices, taux de change, petrole et or</p>
        </div>
        <button
          type="button"
          className="refresh"
          onClick={() => void load(true)}
          disabled={loading}
        >
          {loading ? "Chargement…" : "Rafraichir"}
        </button>
      </div>

      {error ? (
        <div className="banner banner-error">
          <p>{error}</p>
        </div>
      ) : null}
      {data?.meta.warning ? <div className="banner banner-warning">{data.meta.warning}</div> : null}

      {data ? (
        <>
          {data.meta.groups.map((group) => {
            const items = data.items.filter((item) => item.group === group.key);
            if (items.length === 0) {
              return null;
            }
            return (
              <div key={group.key} className="market-group">
                <h4>{group.label}</h4>
                <div className="market-grid">
                  {items.map((item) => (
                    <MarketCard key={item.symbol} item={item} />
                  ))}
                </div>
              </div>
            );
          })}

          <p className="footnote">
            Indices : CNBC, derniere seance publiee. Changes et petrole : FRED (St. Louis Fed).
            Or : cours spot de gold-api.com. Courbe : cloture quotidienne de l'or sur six mois
            (contrat a terme COMEX via Yahoo Finance, ou jeton adosse a l'or PAXG via Kraken).
            Ce ne sont pas des cours en temps reel, et rien ici n'est un conseil en investissement.
          </p>
        </>
      ) : (
        <p className="empty-row">{loading ? "Chargement des cours…" : "Aucun cours disponible."}</p>
      )}
    </section>
  );
}
