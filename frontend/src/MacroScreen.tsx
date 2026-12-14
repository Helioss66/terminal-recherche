import { useEffect, useState } from "react";

import { ApiError, fetchMacro } from "./api";
import type { GdpCountry, GdpPoint, MacroResponse } from "./types";

const PALETTE = ["#f2b544", "#6aa8ff", "#4fd18b", "#ef6f6f", "#b58cff", "#4fd1d1"];

function formatBig(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1e9) {
    return `${(value / 1e9).toLocaleString("fr-FR", { maximumFractionDigits: 0 })} Md`;
  }
  if (abs >= 1e6) {
    return `${(value / 1e6).toLocaleString("fr-FR", { maximumFractionDigits: 0 })} M`;
  }
  return value.toLocaleString("fr-FR", { maximumFractionDigits: 0 });
}

function formatPercent(value: number): string {
  return `${value.toLocaleString("fr-FR", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })} %`;
}

function formatAxis(value: number, mode: "gdp" | "growth"): string {
  return mode === "growth" ? formatPercent(value) : `${formatBig(value)} $`;
}

function latest(points: GdpPoint[]): GdpPoint | null {
  return points.length > 0 ? points[points.length - 1] : null;
}

function GdpChart({ countries, mode }: { countries: GdpCountry[]; mode: "gdp" | "growth" }) {
  const years = Array.from(
    new Set(countries.flatMap((country) => country[mode].map((point) => point.year))),
  ).sort((a, b) => a - b);

  if (years.length === 0) {
    return <p className="empty-row">Aucune annee disponible pour ces pays.</p>;
  }

  const width = 780;
  const height = 300;
  const left = 84;
  const right = 16;
  const top = 16;
  const bottom = 30;
  const values = countries.flatMap((country) => country[mode].map((point) => point.value));
  const maxValue = Math.max(...values, 0);
  const minValue = Math.min(...values, 0);
  const span = maxValue - minValue || 1;
  const firstYear = years[0];
  const lastYear = years[years.length - 1];
  const x = (year: number) =>
    left +
    (years.length === 1
      ? 0
      : ((year - firstYear) / (lastYear - firstYear)) * (width - left - right));
  const y = (value: number) => top + (1 - (value - minValue) / span) * (height - top - bottom);
  const tickStep = Math.max(1, Math.ceil(years.length / 8));

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="chart"
      role="img"
      aria-label={mode === "gdp" ? "PIB par pays" : "Croissance du PIB par pays"}
    >
      {[0, 0.5, 1].map((ratio) => {
        const value = minValue + span * ratio;
        return (
          <g key={ratio}>
            <line x1={left} x2={width - right} y1={y(value)} y2={y(value)} className="chart-axis" />
            <text x={left - 8} y={y(value) + 3} textAnchor="end" className="chart-scale">
              {formatAxis(value, mode)}
            </text>
          </g>
        );
      })}
      {years.map((year, index) =>
        index % tickStep === 0 || year === lastYear ? (
          <text
            key={year}
            x={x(year)}
            y={height - 10}
            textAnchor="middle"
            className="chart-label"
          >
            {year}
          </text>
        ) : null,
      )}
      {countries.map((country, index) => {
        const color = PALETTE[index % PALETTE.length];
        const byYear = new Map(country[mode].map((point) => [point.year, point.value]));
        const segments: { year: number; value: number }[][] = [];
        let current: { year: number; value: number }[] = [];
        for (const year of years) {
          const value = byYear.get(year);
          if (value === undefined) {
            if (current.length > 0) {
              segments.push(current);
            }
            current = [];
          } else {
            current.push({ year, value });
          }
        }
        if (current.length > 0) {
          segments.push(current);
        }

        return (
          <g key={country.code}>
            {segments.map((segment, segmentIndex) => (
              <path
                key={segmentIndex}
                d={segment
                  .map((point, pointIndex) => `${pointIndex === 0 ? "M" : "L"}${x(point.year)},${y(point.value)}`)
                  .join(" ")}
                fill="none"
                stroke={color}
                strokeWidth={2}
              />
            ))}
            {country[mode].map((point) => (
              <circle key={point.year} cx={x(point.year)} cy={y(point.value)} r={2.6} fill={color}>
                <title>{`${country.name} · ${point.year} · ${formatAxis(point.value, mode)}`}</title>
              </circle>
            ))}
          </g>
        );
      })}
    </svg>
  );
}

function CountryTable({
  countries,
  onOpenCompany,
}: {
  countries: GdpCountry[];
  onOpenCompany: (ticker: string) => void;
}) {
  return (
    <div className="table-wrap macro-table-wrap">
      <table className="macro-table">
        <thead>
          <tr>
            <th>Pays</th>
            <th className="num-col">PIB</th>
            <th className="num-col">Croissance</th>
            <th>Entreprises principales</th>
          </tr>
        </thead>
        <tbody>
          {countries.map((country) => {
            const gdp = latest(country.gdp);
            const growth = latest(country.growth);
            return (
              <tr key={country.code}>
                <td>
                  {country.name}
                  <span className="country-code">{country.code}</span>
                </td>
                <td className="num-col">{gdp ? `${formatBig(gdp.value)} $ (${gdp.year})` : "—"}</td>
                <td className={growth && growth.value < 0 ? "num-col neg" : "num-col"}>
                  {growth ? `${formatPercent(growth.value)} (${growth.year})` : "—"}
                </td>
                <td>
                  <div className="company-list">
                    {country.companies.map((company) =>
                      company.ticker_us ? (
                        <button
                          key={company.ticker}
                          type="button"
                          className="company-link"
                          title={`Ouvrir ${company.ticker_us} dans l'ecran 1`}
                          onClick={() => onOpenCompany(company.ticker_us as string)}
                        >
                          {company.name}
                          <small>{company.ticker}</small>
                        </button>
                      ) : (
                        <span key={company.ticker} className="company-tag">
                          {company.name}
                          <small>{company.ticker}</small>
                        </span>
                      ),
                    )}
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default function MacroScreen({
  onOpenCompany,
}: {
  onOpenCompany: (ticker: string) => void;
}) {
  const [data, setData] = useState<MacroResponse | null>(null);
  const [codes, setCodes] = useState<string[] | null>(null);
  const [mode, setMode] = useState<"gdp" | "growth">("gdp");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load(selection: string[] | null, refresh = false): Promise<void> {
    setLoading(true);
    setError(null);
    try {
      const payload = await fetchMacro(selection, { refresh });
      setData(payload);
      setCodes(selection ?? payload.meta.default);
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "La Banque mondiale ne repond pas.",
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load(null);
    // Un seul chargement a l'ouverture de l'ecran.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const chosen = codes ?? data?.meta.default ?? [];
  const selected = data ? data.countries : [];

  function toggle(code: string): void {
    const next = chosen.includes(code)
      ? chosen.filter((item) => item !== code)
      : [...chosen, code];
    if (next.length === 0 || next.length > 6) {
      return;
    }
    setCodes(next);
    void load(next);
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h3>PIB des pays</h3>
          <p className="panel-sub">Evolution du produit interieur brut et principales entreprises</p>
        </div>
        <div className="panel-actions">
          <div className="tabs">
            <button
              type="button"
              className={mode === "gdp" ? "tab active" : "tab"}
              onClick={() => setMode("gdp")}
            >
              PIB en dollars
            </button>
            <button
              type="button"
              className={mode === "growth" ? "tab active" : "tab"}
              onClick={() => setMode("growth")}
            >
              Croissance %
            </button>
          </div>
          <button
            type="button"
            className="refresh"
            onClick={() => void load(chosen, true)}
            disabled={loading}
          >
            {loading ? "Chargement…" : "Rafraichir"}
          </button>
        </div>
      </div>

      {error ? (
        <div className="banner banner-error">
          <p>{error}</p>
        </div>
      ) : null}
      {data?.meta.warning ? <div className="banner banner-warning">{data.meta.warning}</div> : null}

      <div className="country-chips">
        {(data?.meta.catalog ?? []).map((country) => (
          <button
            key={country.code}
            type="button"
            className={chosen.includes(country.code) ? "country-chip active" : "country-chip"}
            onClick={() => toggle(country.code)}
          >
            {country.name}
          </button>
        ))}
      </div>
      <p className="asof-hint">Choisis de 1 a 6 pays.</p>

      {data ? (
        <>
          <GdpChart countries={selected} mode={mode} />
          <div className="chart-legend">
            {selected.map((country, index) => (
              <span key={country.code} className="legend-item">
                <span
                  className="legend-swatch"
                  style={{ background: PALETTE[index % PALETTE.length] }}
                />
                {country.name}
              </span>
            ))}
          </div>
          <CountryTable countries={selected} onOpenCompany={onOpenCompany} />
        </>
      ) : (
        <p className="empty-row">
          {loading ? "Chargement du PIB…" : "Aucune donnee disponible."}
        </p>
      )}

      <p className="footnote">
        Source : {data?.meta.source ?? "Banque mondiale"}. PIB en dollars courants et croissance
        annuelle du PIB. Une valeur par annee, de {data ? data.meta.period[0] : "…"} a{" "}
        {data ? data.meta.period[1] : "…"}. Md = milliard. Les entreprises sont une
        selection de grands groupes cotes, pas une liste complete. Un groupe cote aux Etats-Unis
        ouvre sa fiche SEC (ecran 1) quand tu cliques dessus. Les exercices recents peuvent manquer :
        la Banque mondiale publie avec du retard.
      </p>
    </section>
  );
}
