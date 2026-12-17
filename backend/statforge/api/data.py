"""Load player-season records for the API from the active data source.

The rows the API serves are the canonical fields (statforge.ingest.fields)
after normalisation, limited to the positions StatForge supports. Reading and
normalising every season is done once and cached, since a local snapshot does
not change while the server runs.
"""

from functools import cache

from statforge.config import SUPPORTED_POSITIONS, SUPPORTED_SEASONS, data_source_name
from statforge.ingest.normalize import NormalizedRow, normalize_row
from statforge.ingest.sources import get_source

_SUPPORTED_POSITIONS = frozenset(SUPPORTED_POSITIONS)


@cache
def _load(source_name: str) -> tuple[NormalizedRow, ...]:
    source = get_source(source_name)
    rows: list[NormalizedRow] = []
    for raw in source.fetch(SUPPORTED_SEASONS):
        row = normalize_row(raw, source.column_map)
        if row["position"] in _SUPPORTED_POSITIONS:
            rows.append(row)
    return tuple(rows)


def player_seasons(season: int | None = None, position: str | None = None) -> list[NormalizedRow]:
    """Canonical player-season rows for the active source, optionally filtered."""
    rows = _load(data_source_name())
    if season is not None:
        rows = tuple(r for r in rows if r["season"] == season)
    if position is not None:
        rows = tuple(r for r in rows if r["position"] == position)
    return [dict(r) for r in rows]
