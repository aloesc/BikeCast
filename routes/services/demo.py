import json
import math
import os
from datetime import timedelta
from pathlib import Path
from random import Random

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db import transaction
from django.utils import timezone

from routes.models import BikeType, RidePlan, RiderProfile, Route, RoutePoint, WeatherSnapshot


def demo_user(username, staff=False):
    user, created = get_user_model().objects.get_or_create(
        username=username, defaults={'is_staff': staff},
    )
    if created and staff:
        user.user_permissions.set(Permission.objects.filter(
            content_type__app_label__in=('routes', 'auth'),
        ))
    password = os.getenv(f'BIKECAST_{username.upper()}_PASSWORD') or None
    if created or password:
        user.set_password(password)
        user.save(update_fields=['password'])
    RiderProfile.objects.get_or_create(user=user)
    return user


def seed_points(route, origin, rng):
    count = rng.randint(8, 20)
    latitude, longitude = origin
    for order in range(count):
        progress = order / (count - 1)
        RoutePoint.objects.get_or_create(route=route, order=order, defaults={
            'latitude': round(latitude + progress * .03, 6),
            'longitude': round(longitude + progress * .05, 6),
            'elevation_m': round(100 + route.elevation_gain_m * math.sin(progress * math.pi)),
        })


def seed_forecast(route, start, rng):
    route.weather.filter(is_demo=True, forecast_time__lt=start).delete()
    for hour in range(48):
        time = start + timedelta(hours=hour)
        rain = round(rng.choice((0, 0, 0, rng.uniform(.1, 2))), 1)
        WeatherSnapshot.objects.get_or_create(
            route=route, forecast_time=time, defaults={
                'is_demo': True,
                'temperature_c': round(19 + 5 * math.sin((time.hour - 8) * math.pi / 12)
                                       + rng.uniform(-1, 1), 1),
                'wind_speed_kmh': round(rng.uniform(4, 19), 1),
                'precipitation_mm': rain, 'humidity': rng.randint(45, 85),
                'cloud_cover': rng.randint(5, 95), 'weather_code': 61 if rain else 2,
            },
        )


@transaction.atomic
def seed_demo():
    rng = Random(42)
    now = timezone.now()
    start = now.replace(minute=0, second=0, microsecond=0)
    if start < now:
        start += timedelta(hours=1)
    rider = demo_user('demo_rider')
    admin = demo_user('demo_admin', staff=True)
    bikes = [
        BikeType.objects.get_or_create(slug=slug, defaults={'name': name})[0]
        for slug, name in [('city', 'Городской'), ('gravel', 'Гравийный'),
                           ('road', 'Шоссейный'), ('mountain', 'Горный')]
    ]
    dataset = Path(__file__).resolve().parents[1] / 'data' / 'demo_seed.json'
    cities = json.loads(dataset.read_text(encoding='utf-8'))
    for city, entry in cities.items():
        for number, (name, distance, gain) in enumerate(entry['routes']):
            route, _ = Route.objects.get_or_create(
                city=city, name=name, created_by=rider, defaults={
                    'distance_km': distance, 'elevation_gain_m': gain, 'is_public': True,
                    'description': f'Веломаршрут по городу {city}.',
                },
            )
            route.bike_types.set([bikes[number], bikes[(number + 1) % len(bikes)]])
            seed_points(route, entry['origin'], rng)
            seed_forecast(route, start, Random(f'42:{city}:{name}'))
    routes = list(rider.routes.all())
    for index, status in enumerate(('done', 'done', 'planned', 'planned', 'cancelled')):
        user = admin if index == 4 else rider
        RidePlan.objects.get_or_create(
            user=user, route=routes[index], note=f'Демо-поездка {index + 1}',
            defaults={'planned_at': start + timedelta(hours=index + 1),
                      'status': status, 'target_pace_kmh': 15},
        )
