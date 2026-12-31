import random
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import List, Optional
from zoneinfo import ZoneInfo

MARGIN = timedelta(minutes=10)  # Between scheduling a post and its time


@dataclass(frozen=True, order=True)
class Window:
    """Hours of the day in which one post goes out."""

    start: time
    end: time


def parse_windows(text: str) -> List[Window]:
    """Reads windows such as 12:00-15:00,18:00-22:00 and sorts them."""
    windows = []
    for item in text.split(","):
        try:
            start, end = (
                datetime.strptime(part.strip(), "%H:%M").time() for part in item.split("-")
            )
        except ValueError:
            raise ValueError(f"'{item.strip()}' is not a range like 12:00-15:00") from None
        if start >= end:
            raise ValueError(f"'{item.strip()}' ends before it starts")
        windows.append(Window(start, end))
    windows.sort()
    for earlier, later in zip(windows, windows[1:]):
        if later.start < earlier.end:
            raise ValueError("the ranges overlap")
    return windows


class Scheduler:
    """Gives every post a random minute in a window of its own."""

    def __init__(self, windows: List[Window], zone: ZoneInfo):
        self._windows = windows
        self._zone = zone

    def local(self, moment: datetime) -> datetime:
        return moment.astimezone(self._zone)

    def next_slot(self, now: datetime, last: Optional[datetime]) -> datetime:
        """A time in the first free window: one that starts after the last post."""
        day = self.local(max(now, last or now)).date()
        while True:
            for window in self._windows:
                start = datetime.combine(day, window.start, self._zone)
                end = datetime.combine(day, window.end, self._zone)
                if last and start <= last:
                    continue
                earliest = max(start, now + MARGIN)
                minutes = int((end - earliest).total_seconds() // 60)
                if minutes > 0:
                    slot = earliest + timedelta(minutes=random.randrange(minutes))
                    if slot.second or slot.microsecond:
                        slot += timedelta(minutes=1)
                    return slot.replace(second=0, microsecond=0)
            day += timedelta(days=1)
