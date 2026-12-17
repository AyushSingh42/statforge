# statforge

A web app that allows users to create their own NFL stats and view them against past seasons of players. Also includes information about how to make good stats in order to provide users with tools to make significant statistics.

Members: Ayush Singh, Jotishwar Mohan, Krish Chadha

## Run it locally

The backend (FastAPI) serves both the JSON API and the chart-builder frontend, so one command runs the whole site.

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # first time only
pip install -e ".[dev]"                              # first time only
python -m statforge.ingest.download_nflverse         # first time only: fetch the data snapshot
python -m statforge.ingest.build_qb_splits            # first time only: build situational EPA
uvicorn statforge.api.main:app --reload
```

Then open http://127.0.0.1:8000/ — pick a season, position and stat (or type a custom
formula) and it draws the chart. The player data is a local nflverse snapshot, so the
site works offline once downloaded.

Set `STATFORGE_DATA_SOURCE=fixture` to run against the small synthetic dataset instead of
the full nflverse snapshot (useful without the downloaded CSVs).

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
and games against opponents whose final regular-season record was above .500.
Each split supports total EPA and EPA per qualifying play.

## API

- `GET /health` — status, version and active data source.
- `GET /api/fields` — canonical fields (identity + numeric stats) with labels.
- `GET /api/seasons` — supported seasons (2016–2025).
- `GET /api/positions` — supported positions (QB/RB/WR/TE).
- `GET /api/player-seasons?season=&position=` — player-season rows as JSON.

See `backend/README.md` for data sources and development.
