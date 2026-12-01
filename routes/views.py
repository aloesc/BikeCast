from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST
from django.views.generic import DetailView, TemplateView

from .forms import CatalogFilterForm
from .services import catalog, charts
from .services.weather import WeatherServiceError, refresh_route_weather


class RouteListView(TemplateView):
    template_name = 'routes/route_list.html'

    def get_context_data(self, **kwargs):
        form = CatalogFilterForm(self.request.GET)
        filters = form.cleaned_data if form.is_valid() else {}
        return super().get_context_data(
            form=form, cards=catalog.catalog_routes(filters), **kwargs,
        )


class RouteDetailView(DetailView):
    template_name = 'routes/route_detail.html'
    context_object_name = 'route'

    def get_queryset(self):
        return catalog.visible_routes(self.request.user)

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            **catalog.route_details(self.object, self.request.user), **kwargs,
        )


def elevation_chart(request, pk):
    route = get_object_or_404(catalog.visible_routes(request.user), pk=pk)
    return charts.elevation_svg(route)


def comfort_chart(request, pk):
    route = get_object_or_404(catalog.visible_routes(request.user), pk=pk)
    return charts.comfort_svg(route)


@staff_member_required(login_url='/accounts/login/')
@require_POST
def refresh_weather(request, pk):
    route = get_object_or_404(catalog.visible_routes(request.user), pk=pk)
    try:
        count = refresh_route_weather(route)
    except WeatherServiceError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f'Обновлено снимков прогноза: {count}.')
    return redirect('route_detail', pk=pk)
