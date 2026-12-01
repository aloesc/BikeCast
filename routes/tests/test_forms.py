from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from routes.forms import RidePlanForm, RouteForm, RoutePointFormSet
from routes.models import Route


def point_data(points):
    data = {
        'points-TOTAL_FORMS': len(points),
        'points-INITIAL_FORMS': sum('id' in point for point in points),
    }
    for index, point in enumerate(points):
        data.update({f'points-{index}-{key}': value for key, value in point.items()})
    return data


class FormTests(TestCase):
    def test_route_rejects_bad_distance_and_elevation(self):
        form = RouteForm(data={
            'name': 'Тропа', 'city': 'Казань', 'distance_km': '0.4',
            'elevation_gain_m': 5001,
        })
        self.assertFalse(form.is_valid())
        self.assertIn('distance_km', form.errors)
        self.assertIn('elevation_gain_m', form.errors)

    def test_ride_rejects_past_departure_and_bad_pace(self):
        route = Route.objects.create(name='Тропа', city='Казань', distance_km=9)
        past = timezone.localtime() - timedelta(hours=1)
        for pace in (7, 36):
            with self.subTest(pace=pace):
                form = RidePlanForm(data={
                    'route': route.pk, 'planned_at': past.strftime('%Y-%m-%dT%H:%M'),
                    'target_pace_kmh': pace, 'status': 'planned',
                })
                self.assertFalse(form.is_valid())
                self.assertIn('planned_at', form.errors)
                self.assertIn('target_pace_kmh', form.errors)

    def test_point_formset_limits(self):
        first = {'order': 1, 'latitude': 55, 'longitude': 49, 'elevation_m': 100}
        for points in [
            [first], [first, {**first, 'latitude': 56}],
            [first, {**first, 'order': 2, 'longitude': 55}],
        ]:
            with self.subTest(points=points):
                self.assertFalse(RoutePointFormSet(point_data(points)).is_valid())
