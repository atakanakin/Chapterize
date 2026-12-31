from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest

from chapterize.publishing.schedule import Scheduler, Window, parse_windows

ISTANBUL = ZoneInfo("Europe/Istanbul")


def at(day, hour, minute=0):
    return datetime(2027, 1, day, hour, minute, tzinfo=ISTANBUL)


@pytest.fixture
def scheduler():
    return Scheduler(parse_windows("18:00-22:00, 12:00-15:00"), ISTANBUL)


def assert_between(slot, start, end):
    assert start <= slot < end


def test_windows_are_sorted():
    windows = parse_windows("18:00-22:00, 9:30-10:00")
    assert windows == [Window(time(9, 30), time(10)), Window(time(18), time(22))]


@pytest.mark.parametrize("text", ["", "12-15", "25:00-26:00", "15:00-12:00", "9:00-12:00,11:00-13:00"])
def test_bad_windows_are_refused(text):
    with pytest.raises(ValueError):
        parse_windows(text)


def test_first_post_goes_to_the_next_window(scheduler):
    for _ in range(50):
        assert_between(scheduler.next_slot(at(1, 3), None), at(1, 12), at(1, 15))


def test_each_window_gets_one_post(scheduler):
    slots, last = [], None
    for _ in range(4):
        last = scheduler.next_slot(at(1, 3), last)
        slots.append(last)
    assert_between(slots[0], at(1, 12), at(1, 15))
    assert_between(slots[1], at(1, 18), at(1, 22))
    assert_between(slots[2], at(2, 12), at(2, 15))
    assert_between(slots[3], at(2, 18), at(2, 22))


def test_posts_follow_the_last_one_already_scheduled(scheduler):
    # Someone scheduled this one by hand, outside the windows.
    assert_between(scheduler.next_slot(at(1, 3), at(5, 16)), at(5, 18), at(5, 22))


def test_only_the_rest_of_a_running_window_is_used(scheduler):
    for _ in range(50):
        assert_between(scheduler.next_slot(at(1, 14, 30), None), at(1, 14, 40), at(1, 15))
    assert_between(scheduler.next_slot(at(1, 14, 55), None), at(1, 18), at(1, 22))


def test_time_is_random_and_on_the_minute(scheduler):
    slots = {scheduler.next_slot(at(1, 3), None) for _ in range(50)}
    assert len(slots) > 10
    assert all(slot.second == slot.microsecond == 0 for slot in slots)
