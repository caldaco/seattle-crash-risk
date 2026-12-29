"""Crash totals must survive assignment, and crashes must land on the right street."""
import pytest


def weights(con, crash_id, column="weight"):
    q = f"SELECT seg_id, {column} FROM assignments WHERE crash_id = ? AND {column} > 0"
    return dict(con.execute(q, [crash_id]).fetchall())


def test_every_assigned_crash_has_total_weight_one(con):
    q = "SELECT sum(weight), sum(weight_arterial) FROM assignments GROUP BY crash_id"
    for equal, arterial in con.execute(q).fetchall():
        assert equal == pytest.approx(1)
        assert arterial == pytest.approx(1)


def test_panel_total_equals_assigned_injury_crashes(con):
    panel = con.execute("SELECT sum(injury) FROM panel").fetchone()[0]
    crashes = con.execute("SELECT count(*) FROM crash_status "
                          "WHERE is_injury AND outcome = 'assigned'").fetchone()[0]
    assert panel == pytest.approx(crashes)


def test_midblock_crash_goes_to_nearest_segment(con):
    assert weights(con, 1) == {1: 1.0}


def test_intersection_crash_is_split_equally(con):
    assert weights(con, 3) == pytest.approx({1: 1 / 3, 2: 1 / 3, 3: 1 / 3})
    assert weights(con, 3, "weight_arterial") == pytest.approx({1: 0.5, 2: 0.5})


def test_unknown_intersection_key_falls_back_to_distance(con):
    assert set(weights(con, 4)) == {1, 2, 3}


def test_freeway_crash_is_excluded_not_moved_to_a_city_street(con):
    assert weights(con, 2) == {}
    outcome = dict(con.execute("SELECT crash_id, outcome FROM crash_status").fetchall())
    assert outcome[2].startswith("freeway")
    assert outcome[5] == "no street within snap distance"
    assert outcome[6] == "no location recorded"


def test_duplicate_report_is_counted_once(con):
    n = con.execute("SELECT count(*) FROM crashes WHERE report_no = 'R8'").fetchone()[0]
    assert n == 1
