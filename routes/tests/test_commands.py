from io import StringIO
from unittest.mock import patch

import requests
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from routes.models import RidePlan, RiderProfile, Route, WeatherSnapshot


class CommandTests(TestCase):
    def test_seed_demo_is_idempotent(self):
        for _ in range(2):
            call_command('seed_demo', stdout=StringIO())
        self.assertEqual(Route.objects.count(), 12)
        self.assertEqual(WeatherSnapshot.objects.count(), 576)
        self.assertEqual(RidePlan.objects.count(), 5)
        self.assertEqual(RiderProfile.objects.count(), 2)
        for route in Route.objects.all():
            self.assertTrue(8 <= route.points.count() <= 20)
            self.assertEqual(route.weather.count(), 48)

    @patch('routes.services.weather.sleep')
    @patch('requests.get')
    def test_refresh_updates_snapshots_and_preserves_cache_on_network_error(self, get, sleep):
        route = Route.objects.create(name='Тропа', city='Казань', distance_km=9)
        for order in range(2):
            route.points.create(order=order, latitude=55 + order, longitude=49)
        payload = {
            'timezone': 'Europe/Moscow',
            'hourly': {
                'time': [timezone.localtime().strftime('%Y-%m-%dT%H:00')],
                'temperature_2m': [20], 'wind_speed_10m': [5],
                'precipitation': [0], 'relative_humidity_2m': [50],
                'cloud_cover': [0], 'weather_code': [0],
            },
        }
        get.return_value.json.return_value = payload
        call_command('refresh_weather', route=route.pk, stdout=StringIO())
        self.assertEqual(route.weather.get().comfort_score, 100)
        payload['hourly']['temperature_2m'] = [18]
        call_command('refresh_weather', route=route.pk, stdout=StringIO())
        self.assertEqual(route.weather.get().comfort_score, 88)
        self.assertEqual(get.call_count, 4)
        get.side_effect = requests.ConnectionError
        stderr = StringIO()
        call_command('refresh_weather', route=route.pk, stderr=stderr)
        self.assertIn('Open-Meteo', stderr.getvalue())
        self.assertEqual(route.weather.get().comfort_score, 88)

    @patch('requests.get')
    def test_refresh_elevation_saves_point_heights(self, get):
        route = Route.objects.create(name='Тропа', city='Казань', distance_km=9)
        for order in range(2):
            route.points.create(order=order, latitude=55, longitude=49 + order)
        get.return_value.json.return_value = {'elevation': [120.0, 118.4]}
        call_command('refresh_weather', route=route.pk, elevation=True, stdout=StringIO())
        self.assertEqual(list(route.points.values_list('elevation_m', flat=True)), [120, 118])
