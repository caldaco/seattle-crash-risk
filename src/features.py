"""Build one segment-by-year table using only information available before each target year."""
import pandas as pd

from src.config import FIRST_TARGET_YEAR, HISTORY_YEARS, SQL


def build_features(con, target_year, known_before, injury="injury", place=None, point_in_time=True):
    """Features and target for one year. See sql/05_features.sql.

    injury:         panel column to count ('injury' = equal split at intersections)
    place:          None for all crashes, or 'midblock' to drop intersection crashes
    point_in_time:  False uses crash dates only, ignoring when each report was filed
    """
    if injury not in {"injury", "injury_arterial"} or place not in {None, "midblock"}:
        raise ValueError("unknown option")
    sql = (SQL / "05_features.sql").read_text()
    # Comment lines are dropped first so the substitutions touch only the query.
    sql = "\n".join(line for line in sql.splitlines() if not line.startswith("--")).format(
        injury=injury,
        known="known_year" if point_in_time else "crash_year",
        place_filter="TRUE" if place is None else f"place = '{place}'")
    con.execute(f"SET VARIABLE target_year = {int(target_year)}")
    con.execute(f"SET VARIABLE known_before = {int(known_before)}")
    con.execute(f"SET VARIABLE history_years = {HISTORY_YEARS}")
    return con.execute(sql).df()


def train_test(con, test_year, **options):
    """Training rows: every earlier target year, with only the reports filed before 1 January of
    the test year. Test rows: the test year, scored against all reports filed since."""
    train = pd.concat([build_features(con, y, known_before=test_year, **options)
                       for y in range(FIRST_TARGET_YEAR, test_year)], ignore_index=True)
    test = build_features(con, test_year, known_before=9999, **options)
    return train, test
