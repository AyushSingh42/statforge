"""Download nflverse play-by-play and build compact regular-season QB splits."""

import argparse
import csv
import gzip
import math
import tempfile
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from statforge.config import SUPPORTED_SEASONS
from statforge.ingest.download_nflverse import _download
from statforge.ingest.fields import QB_SPLIT_FIELD_NAMES, QB_SPLITS
from statforge.ingest.sources.nflverse import SNAPSHOT_DIR, SPLIT_FILE_TEMPLATE
from statforge.ingest.verify import parse_seasons

RELEASE = "https://github.com/nflverse/nflverse-data/releases/download"
SCHEDULE_URL = f"{RELEASE}/schedules/games.csv"
PBP_URL = f"{RELEASE}/pbp/play_by_play_{{season}}.csv.gz"
PBP_COLUMNS = {
    "game_id",
    "season_type",
    "play_type",
    "passer_player_id",
    "qb_epa",
    "down",
    "wp",
    "yardline_100",
    "defteam",
}


def _number(value: str | None) -> float:
    return math.nan if value is None or value in ("", "NA") else float(value)


def winning_opponents(schedule: Iterable[Mapping[str, str]], season: int) -> dict[str, set[str]]:
    """Map game IDs to participating teams with final records strictly above .500."""
    games: dict[str, tuple[str, str]] = {}
    wins_minus_losses: Counter[str] = Counter()
    for game in schedule:
        if game["season"] != str(season) or game["game_type"] != "REG":
            continue
        margin = _number(game["result"])
        if not math.isfinite(margin):
            continue
        home, away = game["home_team"], game["away_team"]
        games[game["game_id"]] = (home, away)
        outcome = int(margin > 0) - int(margin < 0)
        wins_minus_losses[home] += outcome
        wins_minus_losses[away] -= outcome
    return {
        game_id: {team for team in teams if wins_minus_losses[team] > 0}
        for game_id, teams in games.items()
    }


def aggregate_splits(
    plays: Iterable[Mapping[str, str]], opponents: Mapping[str, set[str]]
) -> dict[str, dict[str, int | float | None]]:
    """Sum nflverse qb_epa for pass plays and track modeled plays for each split."""
    totals: defaultdict[str, defaultdict[str, float]] = defaultdict(lambda: defaultdict(float))
    samples: defaultdict[str, Counter[str]] = defaultdict(Counter)
    for play in plays:
        if play["season_type"] != "REG" or play["play_type"] not in {"pass", "qb_spike"}:
            continue
        player = play["passer_player_id"]
        epa = _number(play["qb_epa"])
        if player in ("", "NA") or not math.isfinite(epa):
            continue
        game_id = play["game_id"]
        if game_id not in opponents:
            raise ValueError(f"Missing completed nflverse schedule result for {game_id}")
        player_totals = totals[player]
        player_samples = samples[player]
        qualifies = {
            "third_down": _number(play["down"]) == 3,
            "competitive": 0.05 < _number(play["wp"]) < 0.95,
            "red_zone": 0 < _number(play["yardline_100"]) <= 20,
            "winning_opp": play["defteam"] in opponents[game_id],
        }
        for key, matched in qualifies.items():
            if matched:
                player_totals[key] += epa
                player_samples[key] += 1

    result = {}
    for player, player_samples in samples.items():
        row: dict[str, int | float | None] = {}
        for key, _, _ in QB_SPLITS:
            row[f"{key}_plays"] = player_samples[key]
            row[f"{key}_epa"] = totals[player][key] if player_samples[key] else None
        result[player] = row
    return result


def _build_season(season: int, output: Path, opponents: Mapping[str, set[str]]) -> None:
    print(f"{season}: downloading and aggregating play-by-play", flush=True)
    with tempfile.TemporaryDirectory(prefix=".qb-splits-", dir=output.parent) as temporary:
        work = Path(temporary)
        pbp_path = work / "pbp.csv.gz"
        _download(PBP_URL.format(season=season), pbp_path)
        with gzip.open(pbp_path, "rt", newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh)
            if missing := PBP_COLUMNS.difference(reader.fieldnames or ()):
                columns = ", ".join(sorted(missing))
                raise ValueError(f"nflverse play-by-play is missing: {columns}")
            splits = aggregate_splits(reader, opponents)
        if not splits:
            raise ValueError(f"No modeled regular-season pass plays found for {season}")
        with (work / output.name).open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=("player_id", *QB_SPLIT_FIELD_NAMES))
            writer.writeheader()
            writer.writerows({"player_id": player, **row} for player, row in splits.items())
        (work / output.name).replace(output)
    print(f"{season}: saved {len(splits)} player splits", flush=True)


def build_snapshot(
    seasons: Sequence[int], snapshot_dir: Path = SNAPSHOT_DIR, *, force: bool = False
) -> None:
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    pending = {}
    for season in dict.fromkeys(seasons):
        output = snapshot_dir / SPLIT_FILE_TEMPLATE.format(season=season)
        if output.exists() and not force:
            print(f"{season}: using existing QB splits", flush=True)
        else:
            pending[season] = output
    if not pending:
        return

    with tempfile.TemporaryDirectory() as temporary:
        schedule_path = Path(temporary) / "schedule.csv"
        _download(SCHEDULE_URL, schedule_path)
        with schedule_path.open(newline="", encoding="utf-8") as fh:
            schedule = list(csv.DictReader(fh))

    with ThreadPoolExecutor(max_workers=5) as executor:
        builds = [
            executor.submit(_build_season, season, output, winning_opponents(schedule, season))
            for season, output in pending.items()
        ]
        for build in builds:
            build.result()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seasons", type=parse_seasons, default=SUPPORTED_SEASONS)
    parser.add_argument("--force", action="store_true", help="rebuild existing QB splits")
    args = parser.parse_args(argv)
    build_snapshot(args.seasons, force=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
