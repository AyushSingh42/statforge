import csv
import gzip
import io

import pytest

from statforge.ingest.build_qb_splits import (
    PBP_COLUMNS,
    SCHEDULE_URL,
    aggregate_splits,
    build_snapshot,
    winning_opponents,
)
from statforge.ingest.sources.nflverse import SPLIT_FILE_TEMPLATE

SCHEDULE = """season,game_type,game_id,home_team,away_team,result
2025,REG,first,AAA,BBB,7
2025,REG,second,BBB,CCC,0
2025,POST,third,BBB,AAA,7
2024,REG,older,BBB,AAA,7
2025,REG,future,BBB,AAA,
"""


def play(**overrides):
    row = {
        "game_id": "first",
        "season_type": "REG",
        "play_type": "pass",
        "passer_player_id": "qb",
        "qb_epa": "1.5",
        "down": "3.0",
        "wp": "0.5",
        "yardline_100": "20.0",
        "defteam": "AAA",
    }
    row.update(overrides)
    return row


def test_only_final_regular_season_winning_records_qualify():
    assert winning_opponents(csv.DictReader(io.StringIO(SCHEDULE)), 2025) == {
        "first": {"AAA"},
        "second": set(),
    }


def test_qb_epa_splits_handle_boundaries_and_missing_values():
    rows = [
        play(),
        play(qb_epa="-1.5", wp="0.05", yardline_100="21", defteam="BBB"),
        play(qb_epa="2", down="2", wp="0.95", defteam="BBB"),
        play(play_type="qb_spike", qb_epa="-0.5", wp="0.05001"),
        play(season_type="POST", qb_epa="100"),
        play(play_type="run", qb_epa="100"),
        play(play_type="no_play", qb_epa="100"),
        play(qb_epa="NA"),
        play(passer_player_id="NA"),
        play(passer_player_id="other", qb_epa="0", wp="", yardline_100="NA"),
    ]
    splits = aggregate_splits(rows, {"first": {"AAA"}})
    assert splits["qb"] == {
        "third_down_epa": -0.5,
        "third_down_plays": 3,
        "competitive_epa": 1,
        "competitive_plays": 2,
        "red_zone_epa": 3,
        "red_zone_plays": 3,
        "winning_opp_epa": 1,
        "winning_opp_plays": 2,
    }
    assert splits["other"]["third_down_epa"] == 0
    assert splits["other"]["competitive_epa"] is None
    assert splits["other"]["competitive_plays"] == 0


def test_unmatched_regular_season_game_fails_the_build():
    with pytest.raises(ValueError, match="first"):
        aggregate_splits([play()], {})


def test_build_snapshot_writes_and_reuses_compact_csv(monkeypatch, tmp_path):
    urls = []

    def download(url, path):
        urls.append(url)
        if url == SCHEDULE_URL:
            path.write_text(SCHEDULE)
        else:
            with gzip.open(path, "wt", newline="") as fh:
                writer = csv.DictWriter(fh, fieldnames=sorted(PBP_COLUMNS))
                writer.writeheader()
                writer.writerow(play())

    monkeypatch.setattr("statforge.ingest.build_qb_splits._download", download)
    build_snapshot([2025], tmp_path)
    build_snapshot([2025], tmp_path)
    assert len(urls) == 2
    with (tmp_path / SPLIT_FILE_TEMPLATE.format(season=2025)).open() as fh:
        row = next(csv.DictReader(fh))
    assert row["player_id"] == "qb"
    assert row["winning_opp_epa"] == "1.5"
