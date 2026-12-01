from django.core.management.base import BaseCommand

from routes.models import Route
from routes.services.weather import (
    WeatherServiceError, refresh_route_elevations, refresh_route_weather,
)


class Command(BaseCommand):
    help = 'Обновить прогноз Open-Meteo для маршрута или всех маршрутов.'

    def add_arguments(self, parser):
        group = parser.add_mutually_exclusive_group()
        group.add_argument('--route', type=int)
        group.add_argument('--all', action='store_true')
        parser.add_argument('--elevation', action='store_true',
                            help='Обновить высоты точек маршрута.')

    def handle(self, *args, **options):
        routes = Route.objects.all()
        if options['route'] is not None:
            routes = routes.filter(pk=options['route'])
        if not routes.exists():
            self.stderr.write('Маршруты для обновления не найдены.')
        refresh = refresh_route_elevations if options['elevation'] else refresh_route_weather
        kind = 'точек' if options['elevation'] else 'снимков'
        for route in routes:
            try:
                count = refresh(route)
            except WeatherServiceError as error:
                self.stderr.write(f'{route}: {error}')
            else:
                self.stdout.write(f'{route}: обновлено {kind} — {count}.')
