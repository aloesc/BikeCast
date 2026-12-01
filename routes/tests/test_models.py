from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from routes.models import RidePlan, Route, RoutePoint, WeatherSnapshot


def snapshot(route, time, **kwargs):
    return WeatherSnapshot.objects.create(route=route, forecast_time=time, **{
        'temperature_c': 20, 'wind_speed_kmh': 5, 'precipitation_mm': 0,
        'humidity': 50, **kwargs,
    })


class ModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.route = Route.objects.create(city='Казань', name='Берег', distance_km=15)

    def test_difficulty_boundaries(self):
        for index, expected in [('19.9', 'easy'), ('20', 'medium'),
                                ('50', 'medium'), ('50.1', 'hard')]:
            with self.subTest(index=index):
                self.route.distance_km = Decimal(index) - 1
                self.route.elevation_gain_m = 10
                self.route.save()
                self.route.refresh_from_db()
                self.assertEqual(self.route.difficulty_index, Decimal(index))
                self.assertEqual(self.route.difficulty, expected)

    def test_unique_route_point_order(self):
        fields = {'route': self.route, 'order': 1, 'latitude': 55, 'longitude': 49}
        RoutePoint.objects.create(**fields)
        with self.assertRaises(IntegrityError), transaction.atomic():
            RoutePoint.objects.create(**fields)

    def test_unique_forecast_time(self):
        now = timezone.now()
        snapshot(self.route, now)
        with self.assertRaises(IntegrityError), transaction.atomic():
            snapshot(self.route, now)

    def test_plan_estimates_and_default_profile(self):
        rider = get_user_model().objects.create_user(username='rider')
        now = timezone.now()
        snapshot(self.route, now + timedelta(hours=2), temperature_c=18)
        snapshot(self.route, now + timedelta(hours=4))
        plan = RidePlan.objects.create(
            user=rider, route=self.route, planned_at=now, target_pace_kmh=15,
        )
        self.assertEqual(plan.estimated_duration_min, 60)
        self.assertEqual(plan.estimated_calories, 510)
        self.assertEqual(plan.comfort_score, 88)
        self.assertEqual(rider.rider_profile.weight_kg, 75)
