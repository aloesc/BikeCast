from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from routes.models import BikeType, RidePlan, RiderProfile, Route
from routes.services import analytics
from routes.services.weather import WeatherServiceError
from routes.tests.test_forms import point_data
from routes.tests.test_models import snapshot


class ViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.rider = get_user_model().objects.create_user(username='rider')
        cls.other = get_user_model().objects.create_user(username='other')
        cls.staff = get_user_model().objects.create_user(username='staff', is_staff=True)
        cls.route = Route.objects.create(
            city='Казань', name='Набережная', distance_km=15, created_by=cls.rider,
        )
        cls.private = Route.objects.create(
            city='Казань', name='Скрытый путь', distance_km=10, is_public=False,
            created_by=cls.rider,
        )
        cls.bike = BikeType.objects.create(name='Городской', slug='city')
        cls.route.bike_types.add(cls.bike)

    def test_guest_login_required_for_plans(self):
        self.assertRedirects(self.client.get('/plans/'), '/accounts/login/?next=/plans/')

    def test_route_detail_and_svg(self):
        departure = timezone.localtime() + timedelta(hours=1)
        snapshot(self.route, departure)
        response = self.client.get(reverse('route_detail', args=[self.route.pk]))
        self.assertContains(response, self.route.name)
        self.assertContains(response, 'Лучшее окно')
        for endpoint in ['elevation_chart', 'comfort_chart']:
            svg = self.client.get(reverse(endpoint, args=[self.route.pk]))
            self.assertContains(svg, '<svg')
            self.assertEqual(svg.headers['Content-Type'], 'image/svg+xml')

    def test_public_catalog_filters_and_private_route_access(self):
        response = self.client.get('/', {
            'city': self.route.city, 'bike_type': self.bike.pk, 'sort': '-distance',
        })
        self.assertContains(response, self.route.name)
        self.assertNotContains(response, self.private.name)
        for endpoint in ['route_detail', 'elevation_chart', 'comfort_chart']:
            url = reverse(endpoint, args=[self.private.pk])
            self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('route_update', args=[self.route.pk])).status_code, 404)
        self.client.force_login(self.rider)
        self.assertContains(self.client.get(reverse('route_detail', args=[self.private.pk])),
                            self.private.name)

    def test_create_and_update_route_with_points(self):
        self.client.force_login(self.rider)
        data = {
            'name': 'Новая тропа', 'city': 'Казань', 'distance_km': '9.5',
            'elevation_gain_m': 123, 'is_public': 'on',
        }
        points = [
            {'order': 1, 'latitude': 55, 'longitude': 49, 'elevation_m': 100},
            {'order': 2, 'latitude': 55.1, 'longitude': 49.1, 'elevation_m': 123},
        ]
        created = self.client.post(reverse('route_create'), {**data, **point_data(points)})
        self.assertEqual(created.status_code, 302)
        route = Route.objects.get(name=data['name'])
        self.assertEqual(route.created_by, self.rider)
        self.assertEqual(route.points.count(), 2)
        first, second = route.points.all()
        points[0].update(id=first.pk, order=2)
        points[1].update(id=second.pk, order=1)
        edited = self.client.post(reverse('route_update', args=[route.pk]),
                                  {**data, **point_data(points)})
        self.assertEqual(edited.status_code, 302)
        self.assertEqual(route.points.first().pk, second.pk)

    def test_create_plan_requires_profile_and_shows_estimates(self):
        self.client.force_login(self.rider)
        url = f"{reverse('plan_create')}?route={self.route.pk}"
        initial = self.client.get(url)
        self.assertTrue(initial.url.startswith('/profile/?next='))
        profile = self.client.post(initial.url, {
            'weight_kg': 75, 'fitness_level': 'medium', 'max_wind_kmh': 25,
        })
        self.assertRedirects(profile, url)
        planned = (timezone.localtime() + timedelta(hours=1)).replace(second=0, microsecond=0)
        snapshot(self.route, planned)
        result = self.client.post(url, {
            'route': self.private.pk, 'planned_at': planned.strftime('%Y-%m-%dT%H:%M'),
            'target_pace_kmh': 15, 'status': 'planned',
        }, follow=True)
        self.assertContains(result, '60 мин')
        self.assertContains(result, '510 ккал')
        plan = RidePlan.objects.get(user=self.rider)
        self.assertEqual(plan.route, self.route)
        self.assertEqual(plan.comfort_score, 100)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse('plan_update', args=[plan.pk])).status_code, 404)

    def test_analytics_and_diagrams(self):
        response = self.client.get(reverse('analytics'))
        self.assertContains(response, 'Сравнение городов')
        self.assertContains(response, self.route.city)
        self.assertNotContains(response, self.private.name)
        for endpoint in ['difficulty_chart', 'top_comfort_chart']:
            self.assertContains(self.client.get(reverse(endpoint)), '<svg')

    def test_register_creates_default_profile(self):
        password = get_user_model().objects.make_random_password()
        response = self.client.post(reverse('register'), {
            'username': 'new_rider', 'password1': password, 'password2': password,
        })
        self.assertRedirects(response, reverse('login'))
        self.assertEqual(RiderProfile.objects.get(user__username='new_rider').weight_kg, 75)

    def test_stale_demo_forecast_is_replayed_for_display(self):
        start = timezone.now().replace(minute=0, second=0, microsecond=0) - timedelta(days=5)
        for hour in range(24):
            snapshot(self.route, start + timedelta(hours=hour), is_demo=True)
        before = self.route.weather.count()
        response = self.client.get(reverse('route_detail', args=[self.route.pk]))
        self.assertContains(response, 'демо-прогноз')
        self.assertContains(response, 'Лучшее окно')
        self.assertContains(response, 'Влажность')
        self.assertContains(response, 'Облачность')
        self.assertEqual(self.route.weather.count(), before)
        svg = self.client.get(reverse('comfort_chart', args=[self.route.pk]))
        self.assertEqual(svg.headers['Content-Type'], 'image/svg+xml')
        self.assertContains(svg, '<svg')

    def test_live_forecast_is_not_marked_as_demo(self):
        snapshot(self.route, timezone.now() + timedelta(hours=1))
        response = self.client.get(reverse('route_detail', args=[self.route.pk]))
        self.assertNotContains(response, 'демо-прогноз')

    def test_analytics_top_comfort_falls_back_to_demo_preview(self):
        start = timezone.now().replace(minute=0, second=0, microsecond=0) - timedelta(days=5)
        for hour in range(24):
            snapshot(self.route, start + timedelta(hours=hour), is_demo=True)
        frame = analytics.top_comfort_routes()
        self.assertFalse(frame.empty)
        self.assertTrue(frame.attrs['demo'])
        self.assertIn(self.route.name, frame['route__name'].tolist())

    @patch('routes.views.refresh_route_weather', side_effect=WeatherServiceError('Сеть недоступна.'))
    def test_weather_refresh_requires_staff_and_post(self, refresh):
        url = reverse('refresh_weather', args=[self.route.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        refresh.assert_not_called()
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertContains(self.client.post(url, follow=True), 'Сеть недоступна.')

    def test_plan_edit_recalculates_estimates(self):
        RiderProfile.objects.create(user=self.rider)
        self.client.force_login(self.rider)
        now = timezone.localtime().replace(second=0, microsecond=0)
        first = now + timedelta(hours=1)
        second = now + timedelta(hours=5)
        snapshot(self.route, first)
        snapshot(self.route, second, temperature_c=18)
        plan = RidePlan.objects.create(
            user=self.rider, route=self.route, planned_at=first, target_pace_kmh=15,
        )
        result = self.client.post(reverse('plan_update', args=[plan.pk]), {
            'planned_at': second.strftime('%Y-%m-%dT%H:%M'),
            'target_pace_kmh': 30, 'status': 'planned',
        })
        self.assertRedirects(result, reverse('plan_list'))
        plan.refresh_from_db()
        self.assertEqual(plan.estimated_duration_min, 30)
        self.assertEqual(plan.estimated_calories, 450)
        self.assertEqual(plan.comfort_score, 88)
