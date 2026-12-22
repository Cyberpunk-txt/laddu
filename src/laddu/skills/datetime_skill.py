"""Portable formatting for local date and time readings."""

from datetime import datetime


def current_time(now: datetime) -> str:
    """Show a 12-hour time without a leading zero."""
    hour = now.hour % 12 or 12
    period = "AM" if now.hour < 12 else "PM"
    return f"It is {hour}:{now.minute:02d} {period}."


def current_date(now: datetime) -> str:
    """Show the day number without platform-specific strftime flags."""
    return f"Today is {now:%A, %B} {now.day}, {now.year}."
