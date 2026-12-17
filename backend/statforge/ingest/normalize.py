"""Map a source's rows onto canonical fields and coerce their types."""

import math
from collections.abc import Mapping
from typing import Any

from statforge.ingest.fields import (
    CORE_STAT_FIELDS,
    OPTIONAL_STAT_FIELDS,
    PASSER_RATING,
    REQUIRED_FIELD_NAMES,
)
from statforge.ingest.sources.base import RawRow

NormalizedRow = dict[str, Any]


class SchemaError(ValueError):
    """The source's columns don't line up with the canonical fields."""


class RowError(ValueError):
    """A single row has a value that can't be coerced."""


def missing_mappings(column_map: Mapping[str, str]) -> list[str]:
    """Canonical fields the source has not mapped."""
    return [name for name in REQUIRED_FIELD_NAMES if name not in column_map]


def missing_columns(column_map: Mapping[str, str], raw: RawRow) -> list[str]:
    """Mapped source columns that are absent from a raw row."""
    return [
        column_map[name]
        for name in REQUIRED_FIELD_NAMES
        if name in column_map and column_map[name] not in raw
    ]


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return isinstance(value, str) and value.strip() in ("", "NA", "NaN")


def _to_number(value: Any, field: str) -> int | float | None:
    if _is_blank(value):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise RowError(f"{field}: {value!r} is not a number") from None
    if not math.isfinite(number):
        raise RowError(f"{field}: {value!r} is not finite")
    return int(number) if number.is_integer() else number


def calculate_passer_rating(row: NormalizedRow) -> float | None:
    attempts = row["pass_attempts"]
    if not attempts or attempts < 0:
        return None
    completions, yards, touchdowns, interceptions = (
        row[name] for name in ("completions", "pass_yards", "pass_td", "interceptions")
    )
    if any(value is None for value in (completions, yards, touchdowns, interceptions)):
        return None
    components = (
        (completions / attempts - 0.3) * 5,
        (yards / attempts - 3) * 0.25,
        touchdowns / attempts * 20,
        2.375 - interceptions / attempts * 25,
    )
    return sum(min(2.375, max(0, component)) for component in components) * 100 / 6


def normalize_row(raw: RawRow, column_map: Mapping[str, str]) -> NormalizedRow:
    """Rename and coerce one row. Missing stats become None, never zero (R3)."""
    if gaps := missing_mappings(column_map):
        raise SchemaError(f"column_map has no entry for: {', '.join(gaps)}")
    if gaps := missing_columns(column_map, raw):
        raise SchemaError(f"source row is missing columns: {', '.join(gaps)}")

    row: NormalizedRow = {}
    for name in ("player_id", "player_name", "position"):
        value = raw[column_map[name]]
        if _is_blank(value):
            raise RowError(f"{name} is blank")
        row[name] = str(value).strip()
    row["position"] = row["position"].upper()

    season = _to_number(raw[column_map["season"]], "season")
    if not isinstance(season, int):
        raise RowError(f"season: {raw[column_map['season']]!r} is not a whole year")
    row["season"] = season

    for name in (field.name for field in CORE_STAT_FIELDS):
        row[name] = _to_number(raw[column_map[name]], name)
    for name in (field.name for field in OPTIONAL_STAT_FIELDS):
        column = column_map.get(name)
        row[name] = _to_number(raw.get(column) if column else None, name)
    row[PASSER_RATING.name] = calculate_passer_rating(row)
    return row
