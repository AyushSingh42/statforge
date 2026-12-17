# StatForge backend

Data ingestion, SQLite storage and the FastAPI app.

## Setup

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                      # tests + coverage (fails under 80%)
ruff check . && ruff format --check .
uvicorn statforge.api.main:app --reload   # chart builder at /
```

## API

The chart builder at `/` uses `/api/fields`, `/api/seasons`, `/api/positions` and
`/api/player-seasons?season=&position=` to read the configured source directly.
The `/fields`, `/seasons` and `/evaluate` endpoints read the imported SQLite
snapshot (`STATFORGE_DB_PATH`) and return 503 if it hasn't been imported yet.

| Endpoint | Returns |
|---|---|
| `GET /health` | Status, version and configured data source. |
| `GET /fields` | The field dictionary (name, label, definition, unit) and dataset version. |
| `GET /seasons` | Imported seasons and positions, plus source attribution and dataset version. |
| `POST /evaluate` | Calculations for the requested seasons, positions and minimums. |

`POST /evaluate` follows [Docs/evaluate-contract.md](../Docs/evaluate-contract.md): seasons and
positions are filtered in SQL with bound parameters, minimums are inclusive and combined with
AND, and invalid formulas return a structured 422. Records are not yet ranked
(`"stage": "calculation_only"`).

## Data sources

Every provider is wrapped in a `DataSource` (`statforge/ingest/sources/base.py`) that declares:

- `info`: name, attribution, URL and version, all recorded with the snapshot
- `column_map`: our canonical field name -> the provider's column name (fields are listed in `statforge/ingest/fields.py`)
- `fetch(seasons)`: yields the provider's regular-season player-season rows

Normalisation, type checks and coverage checks are shared, so a new source only needs those three things.

### nflverse snapshot

`nflverse` is the initial production source. It reads a local snapshot rather
than making live network requests during application use or verification.
Download the supported history once (or use `--force` to refresh it):

```bash
python -m statforge.ingest.download_nflverse
python -m statforge.ingest.build_qb_splits
python -m statforge.ingest.verify --source nflverse
```

The CSVs are ignored by Git; `data/nflverse/manifest.json` records the retrieval
time, source URLs, and SHA-256 checksums so a snapshot can be audited or
recreated. It is the default source; set `STATFORGE_DATA_SOURCE=fixture` for
the synthetic test data. nflverse data is attributed in source metadata; check
the relevant release metadata before a new kind of data is added.

The optional QB split build downloads the [nflverse schedules](https://github.com/nflverse/nflverse-data/releases/tag/schedules)
and one compressed [play-by-play file](https://github.com/nflverse/nflverse-data/releases/tag/pbp)
per season. It keeps only compact `qb_splits_reg_*.csv` summaries under `data/nflverse/`.
Use `--seasons 2025` to build one season or `--force` to rebuild. Restart the server
after updating snapshots used by the chart builder, and re-run the importer to
update the SQLite snapshot.

Splits sum nflverse `qb_epa` for regular-season pass plays and spikes with a
modeled value. This includes sacks and excludes scrambles and nullified plays.
WP uses the offense's pre-play probability. Red-zone plays start inside or on
the opponent's 20. Opponents qualify when their final regular-season wins exceed
their losses, equivalent to a win percentage above .500 when ties count as half
a win. Each split keeps a modeled play count for computing rates. A split with
no modeled plays has no EPA value. Without a split snapshot, season stats remain
available. Passing EPA per attempt plus sack uses the season totals. ANY/A uses
signed `sack_yards_lost`, so sack yardage reduces the numerator.

## SQLite snapshot

The importer verifies a source, then writes `data/statforge.sqlite3` (override with
`--db` or `STATFORGE_DB_PATH`). The SQLite endpoints open it read-only through
`statforge.db.connect`.

```bash
python -m statforge.ingest.importer                       # nflverse, 2016-2025
python -m statforge.ingest.importer --source fixture      # synthetic data, no download
```

Tables: `player_seasons` (one row per player per season, canonical field names),
`players`, `field_definitions` (the R1 dictionary) and `dataset_metadata` (source,
attribution, retrieval version, import time and a content-derived `dataset_version`).

- Each run rebuilds the database in a temp file and swaps it in, so re-importing never
  adds rows and a failed import leaves the previous snapshot in place.
- For repeated player-season rows, the importer sums counting stats and recalculates
  passer rating from the combined totals. It leaves CPOE unavailable without a
  count of modeled pass attempts per stint. A missing component of an additive
  stat makes the season total unavailable.
- Rows outside QB/RB/WR/TE are skipped.

### Adding another source

1. Copy `statforge/ingest/sources/template.py` to `statforge/ingest/sources/<name>.py` and fill in the TODOs.
   If the provider publishes a CSV, you can register a `CsvSource` with a `column_map` instead of writing a class.
2. Register it in `SOURCES` in `statforge/ingest/sources/__init__.py`.
3. Verify it covers 2016–2025 for QB/RB/WR/TE:

   ```bash
   python -m statforge.ingest.verify --source <name>            # default seasons 2016-2025
   python -m statforge.ingest.verify --source <name> --seasons 2019
   ```

   Exit code 0 means usable, 1 lists the problems, 2 means bad arguments.
4. Select it with `STATFORGE_DATA_SOURCE=<name>` (default: `nflverse`).

The `fixture` source (`data/fixtures/player_seasons_sample.csv`) is synthetic data used by tests and CI, which never call a live sports API.
Its `FX-QB-01` rows match the proposal's worked example (QB Score = 7.75).
