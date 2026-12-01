import pandas as pd
from django.db.models import Count

from routes.models import DIFFICULTY_CHOICES, STATUS_CHOICES, Route
from .calculations import difficulty_index, estimate_duration
from .forecasts import visible_forecast


def public_routes_frame():
    fields = ['city', 'difficulty', 'distance_km', 'elevation_gain_m']
    rows = Route.objects.filter(is_public=True).values(*fields)
    frame = pd.DataFrame.from_records(rows, columns=fields)
    frame['distance_km'] = frame['distance_km'].astype(float)
    return frame


def city_summary():
    frame = public_routes_frame()
    frame['index'] = [
        float(difficulty_index(distance, gain))
        for distance, gain in zip(frame.distance_km, frame.elevation_gain_m)
    ]
    return frame.groupby('city', as_index=False).agg(
        route_count=('city', 'size'),
        mean_distance_km=('distance_km', 'mean'),
        max_distance_km=('distance_km', 'max'),
        mean_elevation_gain_m=('elevation_gain_m', 'mean'),
        mean_difficulty=('index', 'mean'),
    ).sort_values(['route_count', 'city'], ascending=[False, True])


def difficulty_distribution():
    counts = dict(
        Route.objects.filter(is_public=True).order_by()
        .values('difficulty').annotate(route_count=Count('pk'))
        .values_list('difficulty', 'route_count')
    )
    frame = pd.DataFrame(DIFFICULTY_CHOICES, columns=['difficulty', 'label'])
    frame['route_count'] = frame['difficulty'].map(counts).fillna(0).astype(int)
    total = frame['route_count'].sum()
    frame['share'] = frame['route_count'] / total if total else 0.0
    return frame


def top_comfort_routes(limit=5):
    fields = ['route_id', 'route__name', 'route__city', 'mean_comfort', 'snapshot_count']
    rows = []
    demo_used = False
    for route in Route.objects.filter(is_public=True).order_by('pk'):
        entries, is_demo = visible_forecast(route)
        demo_used = demo_used or is_demo
        scores = [float(entry.comfort_score) for entry in entries]
        if len(scores) < 24:
            continue
        rows.append({
            'route_id': route.pk, 'route__name': route.name, 'route__city': route.city,
            'mean_comfort': sum(scores) / len(scores), 'snapshot_count': len(scores),
        })
    frame = pd.DataFrame.from_records(rows, columns=fields)
    frame.attrs['demo'] = demo_used
    return frame.sort_values(
        ['mean_comfort', 'route_id'], ascending=[False, True],
    ).head(limit)


def duration_vs_elevation():
    frame = public_routes_frame()[['distance_km', 'elevation_gain_m']].copy()
    frame['estimated_duration_min'] = [
        estimate_duration(distance, 15, gain)
        for distance, gain in zip(frame.distance_km, frame.elevation_gain_m)
    ]
    elevation = frame['elevation_gain_m']
    duration = frame['estimated_duration_min']
    frame.attrs['pearson_r'] = (
        float(elevation.corr(duration))
        if elevation.nunique() > 1 and duration.nunique() > 1 else None
    )
    return frame


def plan_stats(user):
    fields = ['route__distance_km', 'estimated_duration_min', 'comfort_score', 'status']
    frame = pd.DataFrame.from_records(user.ride_plans.values(*fields), columns=fields)
    scores = frame['comfort_score'].dropna()
    counts = frame['status'].value_counts()
    return pd.DataFrame([{
        'total_km': float(frame['route__distance_km'].sum()),
        'total_minutes': int(frame['estimated_duration_min'].sum()),
        'mean_comfort': float(scores.mean()) if not scores.empty else None,
        **{status: int(counts.get(status, 0)) for status, _ in STATUS_CHOICES},
    }])
