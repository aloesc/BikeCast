from datetime import timedelta
from io import BytesIO
from threading import Lock

import matplotlib

matplotlib.use('Agg')

from django.http import HttpResponse
from django.utils import timezone
from matplotlib.backends.backend_svg import FigureCanvasSVG
from matplotlib.dates import DateFormatter, HourLocator
from matplotlib.figure import Figure

from . import analytics
from .calculations import best_window
from .forecasts import visible_forecast


render_lock = Lock()
GREEN = '#176354'


def chart(draw, xlabel, ylabel):
    with render_lock:
        figure = Figure(figsize=(8, 3.3), layout='constrained')
        axis = figure.subplots()
        axis.set(xlabel=xlabel, ylabel=ylabel)
        axis.grid(axis='y', alpha=.2)
        axis.spines[['top', 'right']].set_visible(False)
        draw(axis)
        output = BytesIO()
        FigureCanvasSVG(figure).print_svg(output)
    return HttpResponse(output.getvalue(), content_type='image/svg+xml')


def no_data(axis):
    axis.text(.5, .5, 'Данных пока нет', ha='center', transform=axis.transAxes)


def elevation_svg(route):
    points = list(route.points.all())

    def draw(axis):
        if points:
            axis.plot([point.order for point in points],
                      [point.elevation_m for point in points], '-o', color=GREEN)
        else:
            no_data(axis)

    return chart(draw, 'Точка маршрута', 'Высота, м')


def comfort_svg(route):
    now = timezone.now()
    snapshots, is_demo = visible_forecast(route, now)
    best = best_window(snapshots)

    def draw(axis):
        axis.set_ylim(0, 105)
        if not snapshots:
            no_data(axis)
            return
        zone = timezone.get_current_timezone()
        axis.set_xlim(now, now + timedelta(hours=48))
        axis.xaxis.set_major_locator(HourLocator(byhour=[0, 6, 12, 18], tz=zone))
        axis.xaxis.set_major_formatter(DateFormatter('%d.%m\n%H:%M', tz=zone))
        axis.plot([row.forecast_time for row in snapshots],
                  [row.comfort_score for row in snapshots], '--' if is_demo else '-o',
                  color=GREEN, markersize=0 if is_demo else 3,
                  label='Демо-прогноз' if is_demo else None)
        axis.scatter(best.forecast_time, best.comfort_score, color='#ac581d', s=55,
                     zorder=3, label='Лучшее окно')
        axis.legend(loc='lower left')

    return chart(draw, 'Время выезда (МСК)', 'Комфорт, баллы')


def difficulty_svg():
    frame = analytics.difficulty_distribution()
    return chart(
        lambda axis: axis.bar(frame.label, frame.route_count, color=GREEN),
        'Сложность', 'Маршруты',
    )


def top_comfort_svg():
    frame = analytics.top_comfort_routes()

    def draw(axis):
        axis.set_xlim(0, 100)
        if frame.empty:
            no_data(axis)
        else:
            axis.barh(frame['route__name'], frame.mean_comfort, color=GREEN)
            axis.invert_yaxis()
            if frame.attrs.get('demo'):
                axis.text(.99, .02, 'демо-данные', transform=axis.transAxes,
                          ha='right', fontsize=8, color='#6c757d')

    return chart(draw, 'Средний комфорт, баллы', '')
