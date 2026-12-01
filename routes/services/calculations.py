from datetime import timedelta
from decimal import Decimal

from django.utils import timezone


def comfort_score(temperature_c, wind_speed_kmh, precipitation_mm, humidity,
                  cloud_cover=0):
    temperature, wind, rain, humidity, clouds = map(
        lambda value: Decimal(str(value)),
        (temperature_c, wind_speed_kmh, precipitation_mm, humidity, cloud_cover),
    )
    score = 100 - 6 * abs(temperature - 20) - 5 * max(0, wind - 10)
    score -= 15 * rain + Decimal('.5') * max(0, humidity - 60)
    score -= Decimal('.2') * max(0, clouds - 80)
    return round(max(Decimal(0), min(Decimal(100), score)), 1)


def comfort_label(score):
    for threshold, label in ((80, 'отлично'), (60, 'хорошо'), (40, 'приемлемо')):
        if score >= threshold:
            return label
    return 'плохо'


def estimate_duration(distance_km, target_pace_kmh, elevation_gain_m):
    distance, pace = (Decimal(str(value)) for value in (distance_km, target_pace_kmh))
    return round(distance / pace * 60 + elevation_gain_m * Decimal('.06'))


def difficulty_index(distance_km, elevation_gain_m):
    return Decimal(str(distance_km)) + Decimal(elevation_gain_m) / 10


def route_difficulty(index):
    if index < 20:
        return 'easy'
    return 'medium' if index <= 50 else 'hard'


def estimate_calories(target_pace_kmh, weight_kg, estimated_duration_min,
                      elevation_gain_m):
    met = next((value for limit, value in ((12, '4'), (16, '6.8'), (20, '8'),
                                          (25, '10'))
                if target_pace_kmh < limit), '12')
    return round(Decimal(met) * Decimal(str(weight_kg)) * estimated_duration_min
                 / 60 + Decimal('.5') * elevation_gain_m)


def nearest_comfort(route, planned_at):
    margin = timedelta(hours=3)
    snapshots = route.weather.filter(forecast_time__range=(
        planned_at - margin, planned_at + margin,
    ))
    nearest = min(snapshots, key=lambda row: abs(row.forecast_time - planned_at),
                  default=None)
    return nearest.comfort_score if nearest else None


def forecast_window(queryset, now=None):
    now = now or timezone.now()
    return queryset.filter(forecast_time__gte=now,
                           forecast_time__lt=now + timedelta(hours=48))


def best_window(snapshots):
    return min(snapshots, key=lambda row: (-row.comfort_score, row.forecast_time),
               default=None)


def ride_estimates(plan):
    from routes.models import RiderProfile

    profile, _ = RiderProfile.objects.get_or_create(user=plan.user)
    route = plan.route
    duration = estimate_duration(
        route.distance_km, plan.target_pace_kmh, route.elevation_gain_m,
    )
    calories = estimate_calories(
        plan.target_pace_kmh, profile.weight_kg, duration, route.elevation_gain_m,
    )
    return duration, calories, nearest_comfort(route, plan.planned_at)
