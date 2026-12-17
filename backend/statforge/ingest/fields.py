"""Canonical field names every data source is mapped onto.

These names are what the formula engine and the API see, so they must not
depend on any particular provider's column names. Definitions and units back
the field dictionary (R1); wording is owned by the formula-engine work and can
be refined here without touching any source adapter.
"""

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    definition: str
    unit: str
    kind: Literal["identity", "stat"]


IDENTITY_FIELDS: tuple[Field, ...] = (
    Field("player_id", "Player ID", "Stable identifier for the player.", "id", "identity"),
    Field("player_name", "Player", "Player's display name.", "text", "identity"),
    Field("position", "Position", "Primary position: QB, RB, WR or TE.", "text", "identity"),
    Field("season", "Season", "NFL season year (regular season only).", "year", "identity"),
)

CORE_STAT_FIELDS: tuple[Field, ...] = (
    Field("games", "Games played", "Regular-season games with a recorded snap.", "games", "stat"),
    Field("pass_attempts", "Passing attempts", "Forward passes thrown.", "attempts", "stat"),
    Field("pass_yards", "Passing yards", "Net yards gained on completed passes.", "yards", "stat"),
    Field("pass_td", "Passing touchdowns", "Touchdown passes thrown.", "touchdowns", "stat"),
    Field(
        "interceptions", "Interceptions", "Passes thrown that were intercepted.", "count", "stat"
    ),
    Field("carries", "Carries", "Rushing attempts.", "attempts", "stat"),
    Field("rush_yards", "Rushing yards", "Net yards gained on carries.", "yards", "stat"),
    Field("receptions", "Receptions", "Passes caught.", "catches", "stat"),
    Field("targets", "Targets", "Passes thrown to the player.", "targets", "stat"),
    Field("rec_yards", "Receiving yards", "Net yards gained on receptions.", "yards", "stat"),
)

QB_SPLITS = (
    ("third_down", "Third down", "on third down"),
    (
        "competitive",
        "5–95% win probability",
        "with pre-play offense WP strictly between 5% and 95%",
    ),
    ("red_zone", "Red zone", "at or inside the opponent's 20-yard line"),
    (
        "winning_opp",
        "Above-.500 opponents",
        "against teams that finished the regular season above .500",
    ),
)
QB_SPLIT_FIELDS = tuple(
    field
    for key, label, situation in QB_SPLITS
    for field in (
        Field(f"{key}_epa", f"{label} EPA", f"Total QB passing EPA {situation}.", "points", "stat"),
        Field(
            f"{key}_plays",
            f"{label} plays",
            f"Pass plays with QB EPA {situation}.",
            "plays",
            "stat",
        ),
    )
)
QB_SPLIT_FIELD_NAMES = tuple(field.name for field in QB_SPLIT_FIELDS)

OPTIONAL_STAT_FIELDS: tuple[Field, ...] = (
    Field("completions", "Completions", "Completed forward passes.", "completions", "stat"),
    Field("sacks", "Sacks taken", "Times sacked as a passer.", "sacks", "stat"),
    Field("sack_yards_lost", "Sack yards lost", "Signed yardage lost on sacks.", "yards", "stat"),
    Field(
        "passing_epa", "Passing EPA", "Total QB EPA on pass attempts and sacks.", "points", "stat"
    ),
    Field(
        "passing_cpoe", "CPOE", "Completion percentage over expected.", "percentage points", "stat"
    ),
    Field("passing_air_yards", "Passing air yards", "Air yards on pass attempts.", "yards", "stat"),
    Field(
        "passing_yac",
        "Passing yards after catch",
        "Yards after the catch on completions.",
        "yards",
        "stat",
    ),
    Field(
        "rushing_epa",
        "Rushing EPA",
        "Total EPA on rushes, including scrambles and kneels.",
        "points",
        "stat",
    ),
    Field("rush_td", "Rushing touchdowns", "Touchdowns scored on rushes.", "touchdowns", "stat"),
    Field(
        "rec_td", "Receiving touchdowns", "Touchdowns scored on receptions.", "touchdowns", "stat"
    ),
    *QB_SPLIT_FIELDS,
)
PASSER_RATING = Field(
    "passer_rating",
    "NFL passer rating",
    "NFL passer rating with each component capped.",
    "rating",
    "stat",
)

STAT_FIELDS = CORE_STAT_FIELDS + OPTIONAL_STAT_FIELDS + (PASSER_RATING,)
ALL_FIELDS: tuple[Field, ...] = IDENTITY_FIELDS + STAT_FIELDS
FIELD_NAMES: tuple[str, ...] = tuple(f.name for f in ALL_FIELDS)
STAT_FIELD_NAMES: tuple[str, ...] = tuple(f.name for f in STAT_FIELDS)
REQUIRED_FIELD_NAMES = tuple(field.name for field in IDENTITY_FIELDS + CORE_STAT_FIELDS)
