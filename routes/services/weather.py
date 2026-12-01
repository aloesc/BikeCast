from collections import defaultdict
from datetime import datetime, timedelta
from datetime import timezone as datetime_timezone
from decimal import Decimal, InvalidOperation
from time import sleep
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from routes.models import WeatherSnapshot

API = 'https://api.open-meteo.com/v1'
FIELDS = {
    'temperature_2m': 'temperature_c',
    'wind_speed_10m': 'wind_speed_kmh',
    'precipitation': 'precipitation_mm',
    'relative_humidity_2m': 'humidity',
    'cloud_cover': 'cloud_cover',
    'weather_code': 'weather_code',
}


class WeatherServiceError(Exception):
    pass


def request_data(endpoint, params):
    for attempt in range(3):
        try:
            response = requests.get(
                f'{API}/{endpoint}', params=params, timeout=10,
                headers={'User-Agent': 'BikeCast/1.0'},
            )
            response.raise_for_status()
        except requests.RequestException as error:
            response = error.response
            if attempt == 2 or (response is not None and response.status_code < 500):
                raise WeatherServiceError('Сервис Open-Meteo недоступен.') from error
            sleep(1)
        else:
            try:
                return response.json()
            except ValueError as error:
                raise WeatherServiceError('Open-Meteo вернул неверный JSON.') from error


def coordinate_params(points):
    return {
        axis: ','.join(str(getattr(point, axis)) for point in points)
        for axis in ('latitude', 'longitude')
    }


def fetch_elevations(points):
    points = list(points)
    elevations = []
    for offset in range(0, len(points), 100):
        batch = points[offset:offset + 100]
        data = request_data('elevation', coordinate_params(batch))
        try:
            values = [round(value) for value in data['elevation']]
            if len(values) != len(batch):
                raise ValueError('Unexpected elevation count')
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise WeatherServiceError('Open-Meteo вернул неверные высоты.') from error
        elevations.extend(values)
    return elevations


def point_forecast(point):
    data = request_data('forecast', {
        **coordinate_params([point]), 'hourly': ','.join(FIELDS),
        'forecast_days': 3, 'timezone': 'auto',
    })
    try:
        offset = data.get('utc_offset_seconds')
        local_zone = (
            datetime_timezone(timedelta(seconds=offset))
            if offset is not None else ZoneInfo(data['timezone'])
        )
        hourly = data['hourly']
        times = hourly['time']
        series = [hourly[field] for field in FIELDS]
        if not times or any(len(values) != len(times) for values in series):
            raise ValueError('Incomplete hourly data')
        for time, *values in zip(times, *series):
            moment = datetime.fromisoformat(time)
            if timezone.is_naive(moment):
                moment = timezone.make_aware(moment, local_zone)
            yield moment.astimezone(datetime_timezone.utc), values
    except (KeyError, TypeError, ValueError, ZoneInfoNotFoundError) as error:
        raise WeatherServiceError('Open-Meteo вернул неверный прогноз.') from error


def summarize_forecasts(points):
    by_hour = defaultdict(list)
    for point in points:
        for moment, values in point_forecast(point):
            by_hour[moment].append(values)
    if not by_hour:
        raise WeatherServiceError('Для обновления прогноза нужны точки маршрута.')
    for moment, rows in sorted(by_hour.items()):
        if len(rows) == len(points):
            yield moment, aggregate_hour(rows)


def aggregate_hour(rows):
    results = {}
    for field, values in zip(FIELDS.values(), zip(*rows)):
        if field == 'weather_code':
            results[field] = max((int(value) for value in values if value is not None),
                                 default=None)
            continue
        numbers = [Decimal(str(value)) for value in values]
        if not all(number.is_finite() for number in numbers):
            raise ValueError('Non-finite weather measurement')
        average = sum(numbers) / len(numbers)
        results[field] = round(average) if field in ('humidity', 'cloud_cover') else round(average, 1)
    return results


def refresh_route_weather(route):
    try:
        forecast = list(summarize_forecasts(list(route.points.all())))
        if not forecast:
            raise ValueError('No common forecast hours')
        with transaction.atomic():
            for moment, values in forecast:
                snapshot = WeatherSnapshot(route=route, forecast_time=moment, **values)
                snapshot.full_clean(validate_unique=False)
                WeatherSnapshot.objects.update_or_create(
                    route=route, forecast_time=moment, defaults={**values, 'is_demo': False},
                )
    except (ValidationError, InvalidOperation, OverflowError, TypeError, ValueError) as error:
        raise WeatherServiceError('Некорректные данные прогноза Open-Meteo.') from error
    return len(forecast)


def refresh_route_elevations(route):
    points = list(route.points.all())
    if not points:
        raise WeatherServiceError('Для обновления высот нужны точки маршрута.')
    elevations = fetch_elevations(points)
    with transaction.atomic():
        route = type(route).objects.select_for_update().get(pk=route.pk)
        for point, elevation in zip(points, elevations):
            point.elevation_m = elevation
        route.points.bulk_update(points, ['elevation_m'])
        route.elevation_gain_m = sum(
            max(0, current - previous)
            for previous, current in zip(elevations, elevations[1:])
        )
        route.save(update_fields=['elevation_gain_m', 'updated_at'])
    return len(points)
