from django.db.models import Q

from routes.models import Route

from .calculations import best_window, estimate_duration
from .forecasts import visible_forecast


SORTS = {
    'distance': 'distance_km', '-distance': '-distance_km',
    'elevation': 'elevation_gain_m', '-elevation': '-elevation_gain_m',
}
DIFFICULTY_COLORS = {'easy': 'success', 'medium': 'warning text-dark', 'hard': 'danger'}


def visible_routes(user):
    if user.is_staff:
        return Route.objects.all()
    access = Q(is_public=True)
    if user.is_authenticated:
        access |= Q(created_by=user)
    return Route.objects.filter(access)


def editable_routes(user):
    if user.is_staff:
        return Route.objects.all()
    return Route.objects.filter(created_by=user)


def catalog_routes(filters):
    routes = Route.objects.filter(is_public=True).prefetch_related('bike_types')
    for key in ('city', 'difficulty'):
        if filters.get(key):
            routes = routes.filter(**{key: filters[key]})
    if filters.get('bike_type'):
        routes = routes.filter(bike_types=filters['bike_type'])
    if filters.get('sort'):
        routes = routes.order_by(SORTS[filters['sort']], 'pk')
    return [route_card(route) for route in routes]


def route_card(route):
    return {
        'route': route, 'difficulty_color': DIFFICULTY_COLORS[route.difficulty],
        'duration': estimate_duration(route.distance_km, 15, route.elevation_gain_m),
    }


def route_details(route, user):
    snapshots, is_demo_preview = visible_forecast(route)
    return {
        **route_card(route), 'points': route.points.all(),
        'best': best_window(snapshots),
        'windows': sorted(snapshots, key=lambda row: (-row.comfort_score, row.forecast_time))[:5],
        'is_demo_preview': is_demo_preview,
        'can_edit': user.is_staff or (user.is_authenticated and user.pk == route.created_by_id),
    }
