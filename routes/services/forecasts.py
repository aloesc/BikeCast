from dataclasses import dataclass
from datetime import timedelta

from django.utils import timezone

from .calculations import forecast_window


@dataclass(frozen=True)
class ForecastEntry:
    """A forecast hour, either stored or shifted from demo data."""

    forecast_time: object
    comfort_score: object
    comfort_label: str
    temperature_c: object
    wind_speed_kmh: object
    precipitation_mm: object
    humidity: int
    cloud_cover: int


def visible_forecast(route, now=None):
    """Return ``(entries, is_demo_preview)`` for the next 48 hours.

    Live snapshots win when they exist. If the route has no future data left
    (for example, a demo database seeded more than two days ago), the stored
    demo hours are replayed on the current clock so the page keeps working
    without pretending to be a real forecast.
    """
    now = now or timezone.now()
    snapshots = list(forecast_window(route.weather.all(), now))
    if snapshots:
        return snapshots, all(getattr(snapshot, 'is_demo', False) for snapshot in snapshots)
    preview = demo_preview(route, now)
    return preview, bool(preview)


def demo_preview(route, now):
    """Map stored demo hours onto the next 48 hours, keeping the daily cycle."""
    pattern = {}
    for row in route.weather.filter(is_demo=True).order_by('forecast_time'):
        pattern.setdefault(row.forecast_time.hour, row)
    if not pattern:
        return []
    start = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    entries = []
    for offset in range(48):
        moment = start + timedelta(hours=offset)
        source = pattern.get(moment.hour)
        if source is None:
            continue
        entries.append(ForecastEntry(
            forecast_time=moment,
            comfort_score=source.comfort_score,
            comfort_label=source.comfort_label,
            temperature_c=source.temperature_c,
            wind_speed_kmh=source.wind_speed_kmh,
            precipitation_mm=source.precipitation_mm,
            humidity=source.humidity,
            cloud_cover=source.cloud_cover,
        ))
    return entries
