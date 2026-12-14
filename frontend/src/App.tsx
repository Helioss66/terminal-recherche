import { useEffect, useLayoutEffect, useRef, useState } from "react";
import type { FormEvent } from "react";

import { ApiError, fetchCompany, fetchFinances } from "./api";
import CompaniesScreen from "./CompaniesScreen";
import MacroScreen from "./MacroScreen";
import MarketsScreen from "./MarketsScreen";
import type {
  CompanyResponse,
  FinanceMetric,
  FinancePeriod,
  FinancesResponse,
  Suggestion,
} from "./types";

const EXAMPLES = ["NVDA", "AAPL", "MSFT", "TSLA"];

type Screen = "societe" | "finances" | "pib" | "marches" | "entreprises";

const NAV: { key: Screen; num: string; label: string }[] = [
  { key: "societe", num: "1", label: "Societe" },
  { key: "finances", num: "2", label: "Finances" },
  { key: "pib", num: "3", label: "PIB" },
  { key: "marches", num: "4", label: "Marches" },
  { key: "entreprises", num: "5", label: "Entreprises" },
];

const SCREEN_LABELS: Record<Screen, string> = {
  societe: "Societe",
  finances: "Finances",
  pib: "PIB des pays",
  marches: "Marches",
  entreprises: "Entreprises",
};

const PANES_KEY = "terminal.panes";
const MAX_PANES = NAV.length;
const PHONE_QUERY = "(max-width: 760px)";

// Sur telephone on montre un seul ecran : les onglets numerotes servent a changer.
function useIsPhone(): boolean {
  const [phone, setPhone] = useState(() => window.matchMedia(PHONE_QUERY).matches);
  useEffect(() => {
    const query = window.matchMedia(PHONE_QUERY);
    const update = () => setPhone(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  return phone;
}

function isScreen(value: unknown): value is Screen {
  return typeof value === "string" && value in SCREEN_LABELS;
}

function readPanes(): Screen[] {
  try {
    const raw = window.localStorage.getItem(PANES_KEY);
    if (raw) {
      const parsed: unknown = JSON.parse(raw);
      if (Array.isArray(parsed) && parsed.length > 0 && parsed.every(isScreen)) {
        return parsed.slice(0, MAX_PANES);
      }
    }
  } catch {
    // Stockage indisponible : on repart sur l'ecran 1.
  }
  return ["societe"];
}

const DATE_FORMAT = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

const DATE_TIME_FORMAT = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "short",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "UTC",
});

const STAMP_FORMAT = new Intl.DateTimeFormat("fr-FR", {
  day: "2-digit",
  month: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "UTC",
});

const SHORT_DATE_FORMAT = new Intl.DateTimeFormat("fr-FR", {
  month: "2-digit",
  year: "2-digit",
  timeZone: "UTC",
});

const MONTHS = [
  "janvier",
  "fevrier",
  "mars",
  "avril",
  "mai",
  "juin",
  "juillet",
  "aout",
  "septembre",
  "octobre",
  "novembre",
  "decembre",
];

function formatDate(value: string | null): string {
  if (!value) {
    return "—";
  }
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : DATE_FORMAT.format(parsed);
}

function formatDateTime(value: string | null): string {
  if (!value) {
    return "—";
  }
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : DATE_TIME_FORMAT.format(parsed);
}

function formatStamp(value: string | null): string {
  if (!value) {
    return "";
  }
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : STAMP_FORMAT.format(parsed);
}

function formatShortDate(value: string): string {
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : SHORT_DATE_FORMAT.format(parsed);
}

function filingIndexUrl(cik: string, accession: string): string {
  const cikInt = cik.replace(/^0+/, "") || cik;
  const compact = accession.replace(/-/g, "");
  return `https://www.sec.gov/Archives/edgar/data/${cikInt}/${compact}/${accession}-index.htm`;
}

function formatFiscalYearEnd(value: string): string {
  if (!/^\d{4}$/.test(value)) {
    return value || "—";
  }
  const month = Number(value.slice(0, 2));
  const day = Number(value.slice(2, 4));
  const label = MONTHS[month - 1] ?? value;
  return `${day} ${label}`;
}

function formatAmount(value: number, metric: FinanceMetric): string {
  if (metric.unit === "%") {
    const sign = metric.key === "revenue_growth" && value > 0 ? "+" : "";
    return `${sign}${value.toLocaleString("fr-FR", {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    })} %`;
  }
  if (metric.unit === "USD/shares") {
    return value.toFixed(2);
  }
  const abs = Math.abs(value);
  const options = { maximumFractionDigits: 2 };
  if (abs >= 1_000_000_000) {
    return `${(value / 1_000_000_000).toLocaleString("fr-FR", options)} Md`;
  }
  if (abs >= 1_000_000) {
    return `${(value / 1_000_000).toLocaleString("fr-FR", options)} M`;
  }
  return value.toLocaleString("fr-FR", { maximumFractionDigits: 0 });
}

function periodLength(days: number): string {
  return days >= 300 ? "12 mois" : "3 mois";
}

function localInputValue(date: Date): string {
  const pad = (part: number) => String(part).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function toIso(value: string): string | null {
  if (!value) {
    return null;
  }
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString();
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="field">
      <span className="field-label">{label}</span>
      <span className="field-value">{value || "—"}</span>
    </div>
  );
}

function MetricChart({
  periods,
  metric,
  cik,
}: {
  periods: FinancePeriod[];
  metric: FinanceMetric;
  cik: string;
}) {
  // Une periode sans ce chiffre (ex. la croissance du CA sur l'exercice le plus
  // ancien) n'a pas de barre : sinon le graphe plante.
  const points = [...periods].reverse().flatMap((period) => {
    const value = period.values[metric.key];
    return value ? [{ period, value }] : [];
  });
  if (points.length === 0) {
    return <p className="empty-row">Aucun chiffre a tracer.</p>;
  }

  const values = points.map((point) => point.value.value);
  const maxValue = Math.max(0, ...values);
  const minValue = Math.min(0, ...values);
  const span = maxValue - minValue || 1;

  const width = 760;
  const height = 210;
  const left = 10;
  const right = 10;
  const top = 18;
  const bottom = 34;
  const plotWidth = width - left - right;
  const plotHeight = height - top - bottom;
  const baseline = top + (maxValue / span) * plotHeight;
  const slot = plotWidth / points.length;
  const barWidth = Math.min(64, slot * 0.62);

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="chart" role="img" aria-label={metric.label}>
      <line x1={left} x2={width - right} y1={baseline} y2={baseline} className="chart-axis" />
      {points.map((point, index) => {
        const barHeight = (Math.abs(point.value.value) / span) * plotHeight;
        const x = left + index * slot + (slot - barWidth) / 2;
        const y = point.value.value >= 0 ? baseline - barHeight : baseline;
        return (
          <g key={point.period.period_end}>
            <title>
              {`${formatDate(point.period.period_end)} · ${formatAmount(point.value.value, metric)} · publie le ${formatDateTime(point.value.available_at)} UTC · clic : depot ${point.value.form} ${point.value.accession_number}`}
            </title>
            <a
              href={filingIndexUrl(cik, point.value.accession_number)}
              target="_blank"
              rel="noreferrer"
            >
              <rect
                x={x}
                y={y}
                width={barWidth}
                height={Math.max(1, barHeight)}
                rx={2}
                className={point.value.value < 0 ? "bar bar-neg" : "bar"}
              />
            </a>
            <text
              x={x + barWidth / 2}
              y={height - 16}
              textAnchor="middle"
              className="chart-label"
            >
              {formatShortDate(point.period.period_end)}
            </text>
          </g>
        );
      })}
      <text x={left} y={12} textAnchor="start" className="chart-scale">
        {formatAmount(Math.max(maxValue, Math.abs(minValue)), metric)} max
      </text>
    </svg>
  );
}

function FinanceTable({
  periods,
  metrics,
  cik,
}: {
  periods: FinancePeriod[];
  metrics: FinanceMetric[];
  cik: string;
}) {
  if (periods.length === 0) {
    return <p className="empty-row">Aucun chiffre publie dans cette vue.</p>;
  }

  const rows = metrics.filter((metric) => periods.some((period) => period.values[metric.key]));

  return (
    <div className="table-wrap">
      <table className="finance-table">
        <thead>
          <tr>
            <th className="metric-col">Ligne</th>
            {periods.map((period) => (
              <th key={period.period_end} className="num-col">
                <span className="period-end">{formatDate(period.period_end)}</span>
                <small>{periodLength(period.days)}</small>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((metric) => (
            <tr key={metric.key}>
              <td className="metric-col">
                {metric.label}
                {metric.computed ? <span className="tag-computed">calcule</span> : null}
              </td>
              {periods.map((period) => {
                const value = period.values[metric.key];
                if (!value) {
                  return (
                    <td key={period.period_end} className="num-col">
                      <span className="num-empty">—</span>
                    </td>
                  );
                }
                const estimate = value.available_at_source !== "acceptance";
                return (
                  <td key={period.period_end} className="num-col">
                    <a
                      className={value.value < 0 ? "num-link num-value neg" : "num-link num-value"}
                      href={filingIndexUrl(cik, value.accession_number)}
                      target="_blank"
                      rel="noreferrer"
                      title={`Ouvre le depot SEC ${value.form || ""} ${value.accession_number} · publie le ${formatDateTime(value.available_at)} UTC`}
                    >
                      {formatAmount(value.value, metric)}
                      <span className="num-time">
                        {estimate ? "~ " : ""}
                        {formatStamp(value.available_at)}
                      </span>
                    </a>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function App() {
  const [query, setQuery] = useState("");
  const [data, setData] = useState<CompanyResponse | null>(null);
  const [finances, setFinances] = useState<FinancesResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<{ message: string; suggestions: Suggestion[] } | null>(null);
  const [financesError, setFinancesError] = useState<string | null>(null);
  const [financeView, setFinanceView] = useState<"annual" | "quarterly">("annual");
  const [chartMetric, setChartMetric] = useState("revenue");
  const [asOfEnabled, setAsOfEnabled] = useState(false);
  const [asOfLocal, setAsOfLocal] = useState(() => localInputValue(new Date()));
  const [panes, setPanes] = useState<Screen[]>(readPanes);
  const [activePane, setActivePane] = useState(0);
  const panesRef = useRef<HTMLDivElement | null>(null);
  const phone = useIsPhone();

  // Deux colonnes : chaque ecran se pose sous le plus court des deux cotes.
  // Les hauteurs different, donc une grille classique laissait de grands trous.
  useLayoutEffect(() => {
    const grid = panesRef.current;
    if (!grid) {
      return;
    }
    const cells = Array.from(grid.querySelectorAll<HTMLElement>(":scope > .pane"));
    const wide = window.matchMedia("(min-width: 1081px)");
    const ROW = 4; // hauteur d'une ligne de grille, en pixels
    const GAP = 12; // espace entre deux ecrans
    let frame = 0;

    const clear = () => {
      cells.forEach((cell) => {
        cell.style.gridColumn = "";
        cell.style.gridRowStart = "";
        cell.style.gridRowEnd = "";
      });
    };

    const place = () => {
      frame = 0;
      if (cells.length < 2 || !wide.matches) {
        clear();
        return;
      }
      clear();
      const heights = cells.map((cell) => Math.ceil(cell.getBoundingClientRect().height));

      // On cherche la coupure qui donne deux colonnes de meme hauteur :
      // les ecrans 1..k a gauche, les suivants a droite. L'ordre de lecture reste
      // le meme et aucun cote ne finit beaucoup plus haut que l'autre.
      const sideOf = (index: number, cut: number) => (index < cut ? 0 : 1);
      let bestCut = 1;
      let bestMax = 0;
      let bestDiff = 0;
      for (let cut = 1; cut < heights.length; cut += 1) {
        const sums = [0, 0];
        const counts = [0, 0];
        heights.forEach((height, index) => {
          const side = sideOf(index, cut);
          sums[side] += height + (counts[side] === 0 ? 0 : GAP);
          counts[side] += 1;
        });
        const max = Math.max(sums[0], sums[1]);
        const diff = Math.abs(sums[0] - sums[1]);
        if (cut === 1 || max < bestMax || (max === bestMax && diff < bestDiff)) {
          bestCut = cut;
          bestMax = max;
          bestDiff = diff;
        }
      }

      const ends = [0, 0];
      cells.forEach((cell, index) => {
        const column = sideOf(index, bestCut);
        const startRow = ends[column] === 0 ? 0 : Math.round((ends[column] + GAP) / ROW);
        const span = Math.max(1, Math.ceil(heights[index] / ROW));
        cell.style.gridColumn = String(column + 1);
        cell.style.gridRowStart = String(startRow + 1);
        cell.style.gridRowEnd = `span ${span}`;
        ends[column] = (startRow + span) * ROW;
      });
    };

    const schedule = () => {
      if (!frame) {
        frame = window.requestAnimationFrame(place);
      }
    };

    place();
    const observer =
      typeof ResizeObserver === "undefined" ? null : new ResizeObserver(schedule);
    cells.forEach((cell) => observer?.observe(cell));
    wide.addEventListener("change", schedule);
    return () => {
      observer?.disconnect();
      wide.removeEventListener("change", schedule);
      if (frame) {
        window.cancelAnimationFrame(frame);
      }
      clear();
    };
  }, [panes, phone]);

  const asOfIso = asOfEnabled ? toIso(asOfLocal) : null;
  const activeScreen = panes[activePane] ?? "societe";
  const secScreen = panes.some((pane) => pane === "societe" || pane === "finances");

  async function load(
    ticker: string,
    options: { refresh?: boolean; asOf?: string | null } = {},
  ): Promise<void> {
    const clean = ticker.trim().toUpperCase();
    if (!clean) {
      return;
    }
    const asOf = options.asOf === undefined ? asOfIso : options.asOf;

    setLoading(true);
    setError(null);
    setFinancesError(null);
    try {
      const company = await fetchCompany(clean, { refresh: options.refresh, asOf });
      setData(company);
      setQuery(clean);
      try {
        const numbers = await fetchFinances(clean, { refresh: options.refresh, asOf });
        setFinances(numbers);
      } catch (caught) {
        setFinances(null);
        setFinancesError(
          caught instanceof ApiError ? caught.message : "Chiffres XBRL indisponibles.",
        );
      }
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError({ message: caught.message, suggestions: caught.suggestions });
      } else {
        setError({ message: "Le serveur local ne repond pas.", suggestions: [] });
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load("NVDA");
    // Un seul chargement au demarrage.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem(PANES_KEY, JSON.stringify(panes));
    } catch {
      // Stockage indisponible : on continue sans memoire.
    }
    if (activePane > panes.length - 1) {
      setActivePane(Math.max(0, panes.length - 1));
    }
  }, [panes, activePane]);

  function showScreen(next: Screen): void {
    setPanes((current) => current.map((pane, index) => (index === activePane ? next : pane)));
  }

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (!event.altKey) {
        return;
      }
      const index = Number(event.key);
      if (Number.isInteger(index) && index >= 1 && index <= NAV.length) {
        event.preventDefault();
        showScreen(NAV[index - 1].key);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // L'ecouteur suit l'ecran actif.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activePane]);

  function addPane(): void {
    if (panes.length >= MAX_PANES) {
      return;
    }
    // On ajoute un ecran qui n'est pas deja ouvert, sinon l'ecran actif.
    const missing = NAV.find((entry) => !panes.includes(entry.key));
    setPanes([...panes, missing ? missing.key : activeScreen]);
    setActivePane(panes.length);
  }

  // Ouvre une societe : dans l'ecran 1 s'il est deja ouvert, sinon a la place de l'ecran actif.
  function openCompany(ticker: string): void {
    const target = panes.indexOf("societe");
    if (target >= 0) {
      setActivePane(target);
    } else {
      showScreen("societe");
    }
    void load(ticker);
  }

  function openAllPanes(): void {
    setPanes(NAV.map((entry) => entry.key));
    setActivePane(0);
  }

  function closePane(index: number): void {
    if (panes.length <= 1) {
      return;
    }
    const next = panes.filter((_, position) => position !== index);
    setPanes(next);
    setActivePane(Math.min(index, next.length - 1));
  }

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    void load(query);
  };

  const currentTicker = data?.company.ticker || query;

  const onToggleAsOf = (checked: boolean) => {
    setAsOfEnabled(checked);
    if (checked) {
      const now = localInputValue(new Date());
      setAsOfLocal(now);
      void load(currentTicker, { asOf: toIso(now) });
    } else {
      void load(currentTicker, { asOf: null });
    }
  };

  const onChangeAsOf = (value: string) => {
    setAsOfLocal(value);
    const iso = toIso(value);
    if (iso) {
      void load(currentTicker, { asOf: iso });
    }
  };

  const periods = finances
    ? financeView === "annual"
      ? finances.annual
      : finances.quarterly
    : [];

  const chartMetrics = finances
    ? finances.meta.metrics.filter((metric) =>
        periods.some((period) => period.values[metric.key]),
      )
    : [];
  const activeChart =
    chartMetrics.find((metric) => metric.key === chartMetric) ?? chartMetrics[0] ?? null;

  const sourceChip =
    activeScreen === "pib"
      ? "Banque mondiale"
      : activeScreen === "finances"
        ? "SEC XBRL"
        : activeScreen === "marches"
          ? "CNBC · FRED · gold-api"
          : data
            ? data.meta.source
            : "SEC EDGAR";

  function renderPlaceholder() {
    return (
      <div className="panel placeholder">
        {loading ? (
          <p>Chargement des donnees SEC…</p>
        ) : (
          <p>Entre un ticker US pour voir la fiche societe.</p>
        )}
      </div>
    );
  }

  function renderCompany() {
    if (!data) {
      return renderPlaceholder();
    }
    return (
      <>
        <section className="panel company">
          <div className="company-head">
            <div>
              <h2>{data.company.name}</h2>
              <p className="company-sub">
                {data.company.sic_description || "Secteur non renseigne"}
                {data.company.exchanges ? ` · ${data.company.exchanges}` : ""}
              </p>
            </div>
            <div className="ticker-chip">
              <span>{data.company.ticker || "—"}</span>
              <small>CIK {data.company.cik}</small>
            </div>
          </div>
          <div className="facts">
            <Field label="Secteur (code SIC)" value={data.company.sic_description} />
            <Field label="Code SIC" value={data.company.sic} />
            <Field label="Etat d'incorporation" value={data.company.state_of_incorporation} />
            <Field label="Cloture d'exercice" value={formatFiscalYearEnd(data.company.fiscal_year_end)} />
            <Field label="Categorie SEC" value={data.company.category} />
            <Field label="Type d'entite" value={data.company.entity_type} />
            <Field
              label="Siege"
              value={[data.company.business_city, data.company.business_state].filter(Boolean).join(", ")}
            />
            <Field label="Anciens noms" value={data.company.former_names} />
            <Field label="Site web" value={data.company.website} />
          </div>
        </section>
      </>
    );
  }

  function renderFinances() {
    return (
      <section className="panel">
        <div className="panel-head">
          <h3>Finances (XBRL SEC)</h3>
          <div className="tabs">
            <button
              type="button"
              className={financeView === "annual" ? "tab active" : "tab"}
              onClick={() => setFinanceView("annual")}
            >
              Annuel ({finances ? finances.annual.length : 0})
            </button>
            <button
              type="button"
              className={financeView === "quarterly" ? "tab active" : "tab"}
              onClick={() => setFinanceView("quarterly")}
            >
              Trimestriel ({finances ? finances.quarterly.length : 0})
            </button>
          </div>
        </div>

        {financesError ? (
          <div className="banner banner-error">
            <p>{financesError}</p>
          </div>
        ) : finances ? (
          <>
            {finances.meta.warning ? (
              <div className="banner banner-warning">{finances.meta.warning}</div>
            ) : null}
            <FinanceTable
              periods={periods}
              metrics={finances.meta.metrics}
              cik={finances.company.cik}
            />
            {activeChart ? (
              <div className="chart-block">
                <div className="chart-head">
                  <span className="chart-title">Graphique</span>
                  <select
                    className="chart-select"
                    value={activeChart.key}
                    onChange={(event) => setChartMetric(event.target.value)}
                  >
                    {chartMetrics.map((metric) => (
                      <option key={metric.key} value={metric.key}>
                        {metric.label}
                      </option>
                    ))}
                  </select>
                  <span className="chart-hint">
                    Survole une barre pour l'heure, clique pour ouvrir le depot SEC.
                  </span>
                </div>
                <MetricChart
                  periods={periods}
                  metric={activeChart}
                  cik={finances.company.cik}
                />
              </div>
            ) : null}
            <p className="footnote">
              Chiffres tires des depots XBRL de la SEC (companyfacts). Chaque nombre porte son
              heure de publication UTC (available_at), sous la valeur. "~" signale une heure
              estimee : l'heure d'acceptation du depot manque, on prend la fin de sa journee.
              Montants en dollars : M = million, Md = milliard. BPA en dollars par action.
              Clique un chiffre ou une barre pour ouvrir l'index du depot SEC qui contient ce
              chiffre. Les marges et la croissance sont calculees depuis ces chiffres : marge =
              resultat / chiffre d'affaires, croissance = exercice courant contre exercice
              precedent. Leur heure est celle du plus tardif des deux nombres utilises.
              {finances.meta.as_of
                ? ` Vue AS OF : seuls les chiffres publies avant ${formatDateTime(finances.meta.as_of)} UTC sont affiches.`
                : ""}
            </p>
          </>
        ) : (
          <p className="empty-row">
            {loading ? "Chargement des chiffres XBRL…" : "Aucun chiffre disponible."}
          </p>
        )}
      </section>
    );
  }

  return (
    <div className={panes.length > 1 ? "app multi" : "app"}>
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark">TR</span>
          <div>
            <h1>Terminal de recherche</h1>
            <p>
              Ecran 1 · fiche · Ecran 2 · finances · Ecran 3 · PIB · Ecran 4 · marches · Ecran 5 ·
              entreprises
            </p>
          </div>
        </div>
        <div className="topbar-right">
          <span className="chip">{sourceChip}</span>
          {secScreen && data && !data.meta.contact_configured ? (
            <span className="chip chip-warning">Email SEC manquant</span>
          ) : null}
        </div>
      </header>

      <div className="nav-row">
        <nav className="nav" aria-label="Ecrans">
          {NAV.map((entry) => {
            const numbers = panes
              .map((pane, index) => (pane === entry.key ? index + 1 : null))
              .filter((value): value is number => value !== null);
            const classes = ["nav-btn"];
            if (activeScreen === entry.key) {
              classes.push("active");
            } else if (numbers.length > 0) {
              classes.push("present");
            }
            return (
              <button
                key={entry.key}
                type="button"
                className={classes.join(" ")}
                onClick={() => {
                  showScreen(entry.key);
                  if (phone) {
                    window.scrollTo({ top: 0 });
                  }
                }}
                title={`Ouvre ${entry.label} dans l'ecran actif (Alt+${entry.num})`}
              >
                <span className="nav-num">{entry.num}</span>
                {entry.label}
                {numbers.length > 0 ? <span className="nav-in-use">{numbers.join("·")}</span> : null}
              </button>
            );
          })}
        </nav>
        <div className="nav-tools">
          {panes.length < MAX_PANES ? (
            <button type="button" className="nav-btn add" onClick={addPane}>
              + Ecran
            </button>
          ) : null}
          {panes.length < MAX_PANES ? (
            <button type="button" className="nav-btn" onClick={openAllPanes}>
              Tout ouvrir
            </button>
          ) : (
            <span className="chip">{MAX_PANES} ecrans ouverts</span>
          )}
        </div>
      </div>
      <p className="workspace-hint">
        Ecran actif : {activePane + 1} · {SCREEN_LABELS[activeScreen]} sur {panes.length}. Les
        boutons 1 a 5 changent l'ecran actif (raccourci Alt+1 a Alt+5). Clique un ecran pour le
        rendre actif. "Tout ouvrir" affiche les cinq ecrans en meme temps.
      </p>

      <main>
        {secScreen ? (
          <>
            <form className="search" onSubmit={onSubmit}>
              <label className="search-label" htmlFor="ticker">
                Ticker US
              </label>
              <div className="search-row">
                <input
                  id="ticker"
                  name="ticker"
                  autoComplete="off"
                  autoCapitalize="characters"
                  placeholder="NVDA"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                />
                <button type="submit" disabled={loading || query.trim().length === 0}>
                  {loading ? "Chargement…" : "Chercher"}
                </button>
              </div>
              <div className="examples">
                {EXAMPLES.map((ticker) => (
                  <button key={ticker} type="button" className="example" onClick={() => void load(ticker)}>
                    {ticker}
                  </button>
                ))}
              </div>
            </form>

            <div className="asof">
              <label className="asof-toggle">
                <input
                  type="checkbox"
                  checked={asOfEnabled}
                  onChange={(event) => onToggleAsOf(event.target.checked)}
                />
                <span>AS OF</span>
              </label>
              {asOfEnabled ? (
                <>
                  <input
                    type="datetime-local"
                    value={asOfLocal}
                    onChange={(event) => onChangeAsOf(event.target.value)}
                  />
                  <span className="asof-hint">
                    Seuls les depots et chiffres publies avant cette heure apparaissent. Heure locale.
                  </span>
                </>
              ) : (
                <span className="asof-hint">Desactive : tout ce qui est publie est affiche.</span>
              )}
            </div>

            {error ? (
              <div className="banner banner-error">
                <p>{error.message}</p>
                {error.suggestions.length > 0 ? (
                  <div className="examples">
                    {error.suggestions.map((suggestion) => (
                      <button
                        key={suggestion.ticker}
                        type="button"
                        className="example"
                        onClick={() => void load(suggestion.ticker)}
                      >
                        {suggestion.ticker} · {suggestion.name}
                      </button>
                    ))}
                  </div>
                ) : null}
              </div>
            ) : null}

            {data?.meta.warning ? <div className="banner banner-warning">{data.meta.warning}</div> : null}
            {data && !data.meta.contact_configured ? (
              <div className="banner banner-warning">
                Ajoute ton email dans <code>.env</code> : <code>SEC_CONTACT_EMAIL=...</code>. La SEC
                peut refuser les requetes sans contact.
              </div>
            ) : null}
          </>
        ) : null}

        <div
          className={!phone && panes.length > 1 ? "panes multi" : "panes"}
          ref={panesRef}
        >
          {(phone ? [activePane] : panes.map((_, position) => position)).map((index) => {
            const pane = panes[index] ?? activeScreen;
            return (
            <div
              key={index}
              className={index === activePane ? "pane active" : "pane"}
              onMouseDown={() => setActivePane(index)}
            >
              <div className="pane-bar">
                <span className="pane-title">
                  <span className="pane-num">{index + 1}</span>
                  {SCREEN_LABELS[pane]}
                </span>
                {panes.length > 1 ? (
                  <button
                    type="button"
                    className="pane-close"
                    onClick={() => closePane(index)}
                    aria-label="Fermer cet ecran"
                    title="Fermer cet ecran"
                  >
                    ×
                  </button>
                ) : null}
              </div>
              <div className="pane-body">
                {pane === "societe" ? renderCompany() : null}
                {pane === "finances" ? renderFinances() : null}
                {pane === "pib" ? <MacroScreen onOpenCompany={openCompany} /> : null}
                {pane === "marches" ? <MarketsScreen /> : null}
                {pane === "entreprises" ? <CompaniesScreen onOpenCompany={openCompany} /> : null}
              </div>
            </div>
            );
          })}
        </div>
      </main>

      <footer>
        <p>
          Sources : SEC EDGAR, Banque mondiale, CNBC, FRED (St. Louis Fed) et gold-api. Outil
          d'etude personnel, pas un conseil en investissement.
        </p>
      </footer>
    </div>
  );
}
