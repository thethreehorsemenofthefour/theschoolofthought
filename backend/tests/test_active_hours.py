import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

from active_hours import normalize_active_hours  # noqa: E402


def test_int_list_passes_through():
    assert normalize_active_hours([9, 10, 11]) == [9, 10, 11]


def test_range_strings_from_generated_config():
    assert normalize_active_hours(["10:00-14:00", "17:00-19:00"]) == [10, 11, 12, 13, 17, 18]


def test_range_with_minutes_includes_last_hour():
    assert normalize_active_hours("09:00-13:30") == [9, 10, 11, 12, 13]


def test_wraps_past_midnight():
    assert normalize_active_hours(["22:00-02:00"]) == [0, 1, 22, 23]


def test_single_hour_strings_and_meridiem():
    assert normalize_active_hours(["9", "14:00", "7pm"]) == [9, 14, 19]


def test_unparseable_falls_back_to_default():
    assert normalize_active_hours(["morning"]) == list(range(8, 23))
    assert normalize_active_hours(None) == list(range(8, 23))
