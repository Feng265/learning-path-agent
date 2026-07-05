from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo

from icalendar import Calendar

from src.config import AppConfig


@dataclass(frozen=True)
class BusyBlock:
    start: datetime
    end: datetime
    summary: str


class CalendarTool:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.tz = ZoneInfo(config.timezone)

    def recommend_slots(self, target_date: date, duration_minutes: int | None = None) -> list[dict[str, str]]:
        duration = duration_minutes or int(self.config.raw.get("calendar", {}).get("slot_minutes", 60))
        day_start = self._parse_clock(self.config.raw.get("calendar", {}).get("day_start", "09:00"))
        day_end = self._parse_clock(self.config.raw.get("calendar", {}).get("day_end", "22:00"))
        start_dt = datetime.combine(target_date, day_start, self.tz)
        end_dt = datetime.combine(target_date, day_end, self.tz)

        busy = sorted(self._load_busy_blocks(target_date), key=lambda item: item.start)
        free = self._free_windows(start_dt, end_dt, busy, duration)
        return [
            {
                "start": slot_start.strftime("%Y-%m-%d %H:%M"),
                "end": slot_end.strftime("%H:%M"),
                "reason": "本地日历未占用",
            }
            for slot_start, slot_end in free[:5]
        ]

    def _load_busy_blocks(self, target_date: date) -> list[BusyBlock]:
        blocks = []
        blocks.extend(self._load_ics_busy_blocks(self.config.calendar_ics_path, target_date))
        blocks.extend(self._load_caldav_busy_blocks(target_date))
        return blocks

    def _load_ics_busy_blocks(self, path: Path, target_date: date) -> list[BusyBlock]:
        if not path.exists():
            return []
        try:
            calendar = Calendar.from_ical(path.read_bytes())
        except Exception:
            return []

        blocks: list[BusyBlock] = []
        for component in calendar.walk("VEVENT"):
            start = component.get("dtstart")
            end = component.get("dtend")
            if not start or not end:
                continue
            start_dt = self._coerce_datetime(start.dt)
            end_dt = self._coerce_datetime(end.dt)
            if start_dt.date() <= target_date <= end_dt.date():
                blocks.append(BusyBlock(start_dt, end_dt, str(component.get("summary", "busy"))))
        return blocks

    def _load_caldav_busy_blocks(self, target_date: date) -> list[BusyBlock]:
        raw = self.config.raw.get("calendar", {})
        url = raw.get("caldav_url")
        username = raw.get("caldav_username")
        password = raw.get("caldav_password")
        if not url or not username or not password:
            return []
        try:
            import caldav

            client = caldav.DAVClient(url=url, username=username, password=password)
            principal = client.principal()
            calendars = principal.calendars()
            blocks: list[BusyBlock] = []
            start = datetime.combine(target_date, time.min, self.tz)
            end = datetime.combine(target_date, time.max, self.tz)
            for calendar in calendars:
                for event in calendar.date_search(start=start, end=end):
                    parsed = Calendar.from_ical(event.data)
                    for component in parsed.walk("VEVENT"):
                        blocks.append(
                            BusyBlock(
                                self._coerce_datetime(component.get("dtstart").dt),
                                self._coerce_datetime(component.get("dtend").dt),
                                str(component.get("summary", "busy")),
                            )
                        )
            return blocks
        except Exception:
            return []

    def _free_windows(
        self,
        day_start: datetime,
        day_end: datetime,
        busy: Iterable[BusyBlock],
        duration_minutes: int,
    ) -> list[tuple[datetime, datetime]]:
        cursor = day_start
        windows: list[tuple[datetime, datetime]] = []
        minimum = timedelta(minutes=duration_minutes)

        for block in busy:
            block_start = max(block.start, day_start)
            block_end = min(block.end, day_end)
            if block_start - cursor >= minimum:
                windows.append((cursor, cursor + minimum))
            if block_end > cursor:
                cursor = block_end

        if day_end - cursor >= minimum:
            windows.append((cursor, cursor + minimum))
        return windows

    def _coerce_datetime(self, value: datetime | date) -> datetime:
        if isinstance(value, datetime):
            if value.tzinfo is None:
                return value.replace(tzinfo=self.tz)
            return value.astimezone(self.tz)
        return datetime.combine(value, time.min, self.tz)

    def _parse_clock(self, value: str) -> time:
        hour, minute = value.split(":", 1)
        return time(hour=int(hour), minute=int(minute))
