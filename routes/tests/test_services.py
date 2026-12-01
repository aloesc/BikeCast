from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import requests
from django.test import SimpleTestCase
from django.utils import timezone

from routes.services.calculations import (
    best_window, comfort_score, estimate_calories, estimate_duration,
)
from routes.services.weather import WeatherServiceError, fetch_elevations, request_data


class CalculationTests(SimpleTestCase):
    def test_ideal_weather(self):
        self.assertEqual(comfort_score(20, 5, 0, 50, 0), Decimal('100.0'))

    def test_heavy_rain(self):
        self.assertEqual(comfort_score(20, 40, 15, 50, 0), Decimal('0.0'))

    def test_score_bounds(self):
        for inputs in [(-70, 200, 300, 100, 100), (20, 0, 0, 0, 0)]:
            with self.subTest(inputs=inputs):
                self.assertTrue(0 <= comfort_score(*inputs) <= 100)
        self.assertEqual(comfort_score(19, 11, 1, 62, 85), Decimal('72.0'))

    def test_duration_accounts_for_climb(self):
        self.assertEqual(estimate_duration(15, 15, 100), 66)
        self.assertEqual(estimate_duration(15, 15, 0), 60)

    def test_calories_use_weight_and_pace_tiers(self):
        for pace, expected in [(11, 350), (12, 560), (16, 650), (20, 800), (25, 950)]:
            with self.subTest(pace=pace):
                self.assertEqual(estimate_calories(pace, 75, 60, 100), expected)
        self.assertEqual(estimate_calories(12, 100, 60, 100), 730)

    def test_equal_best_scores_favor_earlier_departure(self):
        now = timezone.now()
        earlier = SimpleNamespace(comfort_score=85, forecast_time=now)
        later = SimpleNamespace(comfort_score=85, forecast_time=now.replace(year=now.year + 1))
        self.assertIs(best_window([later, earlier]), earlier)


class WeatherClientTests(SimpleTestCase):
    @patch('routes.services.weather.sleep')
    @patch('requests.get', side_effect=requests.ConnectionError)
    def test_network_failure_retries_twice(self, get, sleep):
        with self.assertRaises(WeatherServiceError):
            request_data('forecast', {})
        self.assertEqual(get.call_count, 3)
        self.assertEqual(sleep.call_count, 2)
        self.assertEqual(get.call_args.kwargs['timeout'], 10)
        self.assertEqual(get.call_args.kwargs['headers'], {'User-Agent': 'BikeCast/1.0'})

    @patch('requests.get')
    def test_elevation_batches_at_one_hundred(self, get):
        get.return_value.json.side_effect = [
            {'elevation': [120.0] * 100}, {'elevation': [118.4]},
        ]
        point = SimpleNamespace(latitude=55.5, longitude=37.5)
        self.assertEqual(fetch_elevations([point] * 101), [120] * 100 + [118])
        params = get.call_args_list[0].kwargs['params']
        self.assertEqual(len(params['latitude'].split(',')), 100)
