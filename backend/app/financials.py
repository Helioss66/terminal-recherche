"""Chiffres XBRL de la SEC, avec une heure de publication par chiffre.

Chaque chiffre vient d'un depot, repere par son accession number. On reprend
l'heure d'acceptation de ce depot. Si le depot est inconnu, on retombe sur la
fin de la journee du depot, marquee comme estimee.

Avec une date AS OF, on ne garde que les chiffres deja publies a cette date.
Pour une meme periode, une version plus recente (retraitement) remplace
l'ancienne.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timezone
from typing import Any

from . import config

# Un exercice annuel fait environ 365 jours, un trimestre environ 91.
ANNUAL_DAYS = (350, 380)
QUARTER_DAYS = (80, 100)

# Chiffres calcules a partir d'autres chiffres.
# only_if_missing : sert de repli quand la SEC ne tague pas la ligne.
COMPUTED_RULES = (
    {"key": "free_cash_flow", "parts": (("operating_cash_flow", 1), ("capex", -1))},
    {
        "key": "liabilities",
        "parts": (("assets", 1), ("equity", -1)),
        "only_if_missing": True,
    },
)

# Ratios en pourcentage : numerateur / denominateur.
RATIO_RULES = (
    {"key": "gross_margin", "numerator": "gross_profit", "denominator": "revenue"},
    {"key": "operating_margin", "numerator": "operating_income", "denominator": "revenue"},
    {"key": "net_margin", "numerator": "net_income", "denominator": "revenue"},
)

# Croissance annuelle : compare un exercice avec le precedent.
GROWTH_RULES = ({"key": "revenue_growth", "metric": "revenue"},)


def _to_date(value: Any) -> date | None:
    raw = str(value or "").strip()
    if not raw:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _published(
    accession: str,
    filed: date | None,
    availability: dict[str, tuple[datetime, str]],
) -> tuple[datetime | None, str]:
    found = availability.get(accession)
    if found and found[0] is not None:
        return _aware(found[0]), found[1] or "acceptance"
    if filed is None:
        return None, "unknown"
    return (
        datetime(filed.year, filed.month, filed.day, 23, 59, 59, tzinfo=timezone.utc),
        "filing_date_fallback",
    )


def parse_companyfacts(
    raw: dict[str, Any],
    availability: dict[str, tuple[datetime, str]],
) -> list[dict[str, Any]]:
    """Transforme la reponse companyfacts en faits chiffres simples."""
    gaap = (raw.get("facts") or {}).get("us-gaap") or {}
    facts: list[dict[str, Any]] = []

    for metric in config.FINANCIAL_METRICS:
        if metric.get("computed"):
            continue
        for rank, tag in enumerate(metric["tags"]):
            units = (gaap.get(tag) or {}).get("units") or {}
            for unit in metric["units"]:
                for entry in units.get(unit) or []:
                    if not isinstance(entry, dict):
                        continue
                    end = _to_date(entry.get("end"))
                    if end is None:
                        continue
                    try:
                        value = float(entry.get("val"))
                    except (TypeError, ValueError):
                        continue

                    start = _to_date(entry.get("start"))
                    accession = str(entry.get("accn") or "").strip()
                    filed = _to_date(entry.get("filed"))
                    available_at, source = _published(accession, filed, availability)
                    if available_at is None:
                        continue

                    facts.append(
                        {
                            "metric": metric["key"],
                            "value": value,
                            "unit": unit,
                            "start": start,
                            "end": end,
                            "days": (end - start).days + 1 if start else None,
                            "form": str(entry.get("form") or ""),
                            "accession_number": accession,
                            "available_at": available_at,
                            "available_at_source": source,
                            "tag_rank": rank,
                        }
                    )

    return facts


def _pick(
    facts: list[dict[str, Any]],
    as_of: datetime | None,
    key_of: Callable[[dict[str, Any]], tuple[Any, ...]],
) -> dict[tuple[Any, ...], dict[str, Any]]:
    """Garde un seul fait par periode, en respectant AS OF.

    On garde la premiere publication. Si un depot plus recent donne une autre
    valeur (retraitement), on prend cette valeur avec sa propre heure.
    """
    groups: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
    for fact in facts:
        if as_of is not None and fact["available_at"] > as_of:
            continue
        groups.setdefault(key_of(fact), []).append(fact)

    picked: dict[tuple[Any, ...], dict[str, Any]] = {}
    for key, candidates in groups.items():
        candidates.sort(key=lambda fact: (fact["available_at"], fact["tag_rank"]))
        first = candidates[0]
        last = candidates[-1]
        picked[key] = last if last["value"] != first["value"] else first
    return picked


def _value(fact: dict[str, Any]) -> dict[str, Any]:
    return {
        "value": fact["value"],
        "unit": fact["unit"],
        "available_at": fact["available_at"],
        "available_at_source": fact["available_at_source"],
        "form": fact["form"],
        "accession_number": fact["accession_number"],
        "computed": False,
    }


def _latest_pair(
    first: dict[str, Any],
    second: dict[str, Any],
) -> tuple[datetime, str, str, str]:
    """Heure de publication d'un chiffre derive : la plus tardive des deux."""
    latest = first if first["available_at"] >= second["available_at"] else second
    source = "acceptance"
    if first["available_at_source"] != "acceptance" or second["available_at_source"] != "acceptance":
        source = "filing_date_fallback"
    return latest["available_at"], source, latest["form"], latest["accession_number"]


def _add_ratios(values: dict[str, dict[str, Any]]) -> None:
    """Marges en pourcentage, calculees depuis les montants de la meme periode."""
    for rule in RATIO_RULES:
        numerator = values.get(rule["numerator"])
        denominator = values.get(rule["denominator"])
        if not numerator or not denominator or denominator["value"] == 0:
            continue
        available_at, source, form, accession = _latest_pair(numerator, denominator)
        values[rule["key"]] = {
            "value": numerator["value"] / denominator["value"] * 100,
            "unit": "%",
            "available_at": available_at,
            "available_at_source": source,
            "form": form,
            "accession_number": accession,
            "computed": True,
        }


def _add_growth(periods: list[dict[str, Any]]) -> None:
    """Croissance annuelle : colonne courante contre colonne precedente."""
    for index in range(len(periods) - 1):
        values = periods[index]["values"]
        previous_values = periods[index + 1]["values"]
        for rule in GROWTH_RULES:
            current = values.get(rule["metric"])
            previous = previous_values.get(rule["metric"])
            if not current or not previous or previous["value"] == 0:
                continue
            available_at, source, form, accession = _latest_pair(current, previous)
            values[rule["key"]] = {
                "value": (current["value"] - previous["value"]) / abs(previous["value"]) * 100,
                "unit": "%",
                "available_at": available_at,
                "available_at_source": source,
                "form": form,
                "accession_number": accession,
                "computed": True,
            }


def _add_computed(values: dict[str, dict[str, Any]]) -> None:
    for rule in COMPUTED_RULES:
        if rule.get("only_if_missing") and rule["key"] in values:
            continue
        parts = [(values.get(key), sign) for key, sign in rule["parts"]]
        if any(part is None for part, _ in parts):
            continue
        total = 0.0
        latest: datetime | None = None
        source = "acceptance"
        accession = ""
        form = ""
        for part, sign in parts:
            assert part is not None
            total += sign * part["value"]
            if latest is None or part["available_at"] > latest:
                latest = part["available_at"]
                accession = part["accession_number"]
                form = part["form"]
            if part["available_at_source"] != "acceptance":
                source = part["available_at_source"]
        values[rule["key"]] = {
            "value": total,
            "unit": "USD",
            "available_at": latest,
            "available_at_source": source,
            "form": form,
            "accession_number": accession,
            "computed": True,
        }


def build_periods(
    facts: list[dict[str, Any]],
    *,
    horizon: str = "annual",
    limit: int = 5,
    as_of: datetime | None = None,
) -> list[dict[str, Any]]:
    """Construit les colonnes de l'ecran 2, de la plus recente a la plus ancienne."""
    bounds = ANNUAL_DAYS if horizon == "annual" else QUARTER_DAYS
    durations = [
        fact
        for fact in facts
        if fact["days"] is not None and bounds[0] <= fact["days"] <= bounds[1]
    ]
    instants = [fact for fact in facts if fact["days"] is None]

    chosen = _pick(durations, as_of, lambda fact: (fact["metric"], fact["start"], fact["end"]))
    balance = _pick(instants, as_of, lambda fact: (fact["metric"], fact["end"]))

    ends = sorted({fact["end"] for fact in chosen.values()}, reverse=True)[:limit]
    periods: list[dict[str, Any]] = []

    for end in ends:
        values: dict[str, dict[str, Any]] = {}
        days = 0
        for fact in chosen.values():
            if fact["end"] == end:
                values[fact["metric"]] = _value(fact)
                days = fact["days"] or days
        for fact in balance.values():
            if fact["end"] == end:
                values[fact["metric"]] = _value(fact)
        _add_computed(values)
        _add_ratios(values)
        if not values:
            continue
        periods.append(
            {
                "period_end": end.isoformat(),
                "days": days,
                "available_at": max(value["available_at"] for value in values.values()),
                "values": values,
            }
        )

    if horizon == "annual":
        _add_growth(periods)

    return periods


def metric_catalog() -> list[dict[str, Any]]:
    """Description des lignes de l'ecran 2, dans l'ordre d'affichage."""
    return [
        {
            "key": metric["key"],
            "label": metric["label"],
            "unit": metric["units"][0],
            "kind": metric["kind"],
            "computed": bool(metric.get("computed")),
        }
        for metric in config.FINANCIAL_METRICS
    ]
