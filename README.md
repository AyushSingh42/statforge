# StatForge

## Presentation Introduction

Standard NFL leaderboards answer questions about published stats. StatForge
gives NFL fans, fantasy players, and students a way to write their own formula
and compare it across players, positions, and seasons. For example, a user can
rank quarterbacks by third-down expected points added (EPA) per play, then compare
that rate with the number of qualifying plays in a scatter plot.

The GitHub build runs locally using 2016–2025 regular-season nflverse snapshots
for QBs, RBs, WRs, and TEs. The local presentation build adds 2026 season-to-date
coverage. The browser calculates chart formulas while the independent
SQLite-backed API evaluates formulas on the server. Using one evaluator for
both paths is future work.

## Application Architecture

```mermaid
flowchart TD
    NFL["nflverse player stats, play-by-play, and schedules"]
    BUILD["Snapshot download and QB split build<br/>Krish Chadha"]
    CSV["Local CSV snapshots"]
    SOURCE["Data-source adapter and normalization<br/>Jotishwar Mohan and Krish Chadha"]
    WEB["FastAPI chart routes and static hosting<br/>Krish Chadha"]
    BROWSER["Browser chart builder<br/>Krish Chadha"]
    IMPORT["SQLite importer<br/>Jotishwar Mohan"]
    DB["Local SQLite snapshot<br/>Schema by Jotishwar Mohan"]
    EVAL["FastAPI evaluation routes<br/>Jotishwar Mohan"]
    FORMULA["Python formula engine<br/>Ayush Singh"]

    NFL --> BUILD --> CSV --> SOURCE
    SOURCE -->|"Canonical player-season rows"| WEB
    WEB <-->|"Frontend files and chart data"| BROWSER
    SOURCE --> IMPORT --> DB --> EVAL
    EVAL <-->|"Formula and result"| FORMULA
```

| Component | Role | Interactions | Languages and libraries | Contributors |
|---|---|---|---|---|
| Snapshot download and QB splits | Download regular-season data and calculate situational QB EPA and play counts. | Read nflverse player stats, play-by-play, and schedules. Write local CSV snapshots. | Python standard library (`urllib`, `csv`, `gzip`) | Krish Chadha |
| Data-source adapter and normalization | Translate provider columns into shared field names and types. | Read the local NFL snapshots or synthetic fixture. Pass canonical rows to the chart API and SQLite importer. | Python, `csv` | Jotishwar Mohan built the adapter framework and normalization. Krish Chadha integrated nflverse and the advanced stats. |
| HTTP API and static hosting | Serve the chart builder, JSON stat data, and formula-evaluation endpoints. | Serve files and data to browsers. Read normalized rows for chart routes. Read SQLite and call the Python formula engine for `POST /evaluate`. | Python, FastAPI, Pydantic, Uvicorn | Jotishwar Mohan built the API scaffold and SQLite-backed endpoints. Krish Chadha added the chart routes and static hosting. |
| SQLite importer and storage | Build a local database of player seasons, field definitions, and dataset metadata. | Import normalized rows from the configured source. Give the SQLite-backed routes read-only access. | Python, `sqlite3`, SQLite | Jotishwar Mohan |
| Server formula engine | Validate arithmetic and evaluate formulas against player-season records. | Use the shared field definitions. Return values or unavailable reasons to the evaluation API. | Python, `ast` | Ayush Singh |
| Browser chart builder | Let users filter players, enter formulas, explore charts and tables, and export results. | Load fields and data from the chart API. Evaluate chart formulas in the browser and produce CSV and PNG files. | HTML, CSS, JavaScript, Chart.js | Krish Chadha |

## Group Members and Roles

- **Ayush Singh** defined the formula grammar and built the Python parser and evaluator.
- **Jotishwar (Jo) Mohan** built the backend scaffold and CI, data-source framework,
  SQLite importer, and SQLite-backed API endpoints.
- **Krish Chadha** built the chart builder and chart API, integrated nflverse,
  and implemented the situational QB stats and exports.

## Run It Locally

Use Python 3.11 or newer. The first setup needs internet access to install Python
packages and fetch nflverse data. Chart.js ships with the repository.

Clone the project and prepare the data once. If you already cloned it, start in
its `backend` directory.

```bash
git clone https://github.com/AyushSingh42/statforge.git
cd statforge/backend
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m statforge.ingest.download_nflverse
.venv/bin/python -m statforge.ingest.build_qb_splits
.venv/bin/python -m statforge.ingest.verify --source nflverse
```

Start the server from `backend/` and leave it running while you use the site.

```bash
.venv/bin/python -m uvicorn statforge.api.main:app --reload
```

Open [StatForge in your browser](http://127.0.0.1:8000/). Choose a season, a
position, and a stat or formula. Once the data is downloaded, the chart builder
works offline.

To use the SQLite-backed `GET /fields`, `GET /seasons`, or `POST /evaluate`
endpoints, build the database from `backend/` with
`.venv/bin/python -m statforge.ingest.importer`.

For a quick chart-builder demo with synthetic data, skip the nflverse commands
and start the server with `STATFORGE_DATA_SOURCE=fixture`.

## The frontend

`frontend/` is a dependency-free static site (HTML/CSS/JS with Chart.js vendored in
`frontend/vendor/`). It calls the API below and renders:

- **Top players (bar):** rank players in a season by any stat or custom formula.
- **Compare two stats (scatter):** plot one stat/formula against another per player.

Custom formulas use the canonical stat field names with `+ - * /` and parentheses, e.g.
`(pass_yards + 25*pass_td - 40*interceptions) / pass_attempts`.

To explore quarterback stats, pick a season and choose a **QB stat preset**. This
sets **Position** to QB. Set **Min pass attempts** to 100 or more to filter out
small season samples. Use **Top players (bar)** for a leaderboard or **Compare two
stats (scatter)** to see the metric against pass attempts or qualifying plays. You
can edit either axis to compare other fields. For example,
`third_down_epa / third_down_plays` charts third-down EPA per qualifying play.

The situational EPA presets cover third down, the red zone (opponent's 20 or
closer), offense win probability strictly between 5% and 95% before the snap,
and games against opponents whose record was above .500 in the schedule snapshot.
Each split supports total EPA and EPA per qualifying play.

### Local presentation build

The presentation demo also includes the following features, which are pending
integration into the GitHub build.

Choose **Career totals (all seasons)** for one row per player across the locally
available seasons (2016 onward), or **All player-seasons** for one row per player
and year. Career rates are computed from the combined totals. Career CPOE is
unavailable because the season files lack the modeled attempt counts needed to
combine it. 2026 is season-to-date and uses standings from completed games.

Use **Export CSV** for every filtered row in the data table, including rows on
later pages, or **Export PNG** for the current chart. The bar chart shows the
number of rows set by **Top**. The remaining ranks stay in the table and CSV.
The reference lines mark the medians of the points on each scatter axis or
of the values shown in the bar chart. These lines are included in the PNG.

## API

- `GET /health` — status, version and active data source.
- `GET /api/fields` — canonical fields (identity + numeric stats) with labels.
- `GET /api/seasons` — supported seasons (2016–2025 in the GitHub build).
- `GET /api/positions` — supported positions (QB/RB/WR/TE).
- `GET /api/player-seasons?season=&position=` — player-season rows as JSON.
- `GET /api/careers?position=` — player career totals in the local presentation build.

See `backend/README.md` for data sources and development.
