"""Features for a target year must not change when anything from that year or later changes."""
import pandas as pd
import pytest

from src.features import build_features, train_test
from src.models import score_all
from tests.conftest import CRASHES, crash, make_db

TARGET = 2020
NOT_FEATURES = ["y", "y_severe"]


def features(con, **options):
    table = build_features(con, TARGET, known_before=9999, **options)
    return table.set_index("seg_id").drop(columns=NOT_FEATURES)


def test_crashes_in_or_after_the_target_year_do_not_change_features(con, tmp_path):
    before = features(con)
    later = [crash(100 + i, (500, 0), date=f"{TARGET + i % 3}-01-01 08:{i:02d}") for i in range(30)]
    folder = tmp_path / "later"
    folder.mkdir()
    after = features(make_db(folder, CRASHES + later))
    pd.testing.assert_frame_equal(before, after)


def test_past_crashes_do_change_features(con, tmp_path):
    """Guards against the test above passing because features ignore everything."""
    folder = tmp_path / "past"
    folder.mkdir()
    extra = [crash(200, (500, 0), date=f"{TARGET - 1}-06-01 08:00")]
    after = features(make_db(folder, CRASHES + extra))
    assert after.injury_1y[1] == features(con).injury_1y[1] + 1


def test_report_filed_after_new_year_is_hidden_until_it_was_filed(con):
    # Crashes 8 and 9 both happened on segment 2 in 2019. Crash 9 was filed in February 2020.
    assert features(con).injury_1y[2] == 1
    assert features(con, point_in_time=False).injury_1y[2] == 2


def test_training_targets_exclude_reports_filed_after_the_cutoff(con):
    known = build_features(con, 2019, known_before=2020).set_index("seg_id").y[2]
    everything = build_features(con, 2019, known_before=9999).set_index("seg_id").y[2]
    assert (known, everything) == (1, 2)


def test_training_years_end_before_the_test_year(con):
    train, test = train_test(con, TARGET)
    assert train.year.max() == TARGET - 1
    assert set(test.year) == {TARGET}
    with pytest.raises(ValueError, match="before the test year"):
        score_all(test, test)
