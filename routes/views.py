from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LogoutView
from django.contrib.messages.views import SuccessMessageMixin
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import (
    CreateView, DeleteView, DetailView, FormView, TemplateView, UpdateView,
)

from .forms import (
    CatalogFilterForm, PlanFilterForm, RidePlanForm, RouteForm, RoutePointFormSet,
    ProfileContinuationForm, RegisterForm, RiderProfileForm, RouteSelectionForm,
)
from .services import catalog, charts
from .services.dashboard import dashboard_context
from .services.planning import plan_summary, save_plan_changes, user_plans
from .services.profiles import save_profile
from .services.route_editing import save_route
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


class RouteEditMixin(LoginRequiredMixin):
    form_class = RouteForm
    template_name = 'routes/route_form.html'

    def get_context_data(self, **kwargs):
        if 'points' not in kwargs:
            kwargs['points'] = RoutePointFormSet(instance=self.object)
        return super().get_context_data(**kwargs)

    def form_valid(self, form):
        points = RoutePointFormSet(self.request.POST, instance=form.instance)
        if not points.is_valid():
            return self.render_to_response(self.get_context_data(form=form, points=points))
        route = save_route(form, points, self.request.user)
        messages.success(self.request, 'Маршрут сохранён.')
        return redirect('route_detail', pk=route.pk)

    def form_invalid(self, form):
        points = RoutePointFormSet(self.request.POST, instance=form.instance)
        return self.render_to_response(self.get_context_data(form=form, points=points))


class RouteCreateView(RouteEditMixin, CreateView):
    pass


class RouteUpdateView(RouteEditMixin, UpdateView):
    def get_queryset(self):
        return catalog.editable_routes(self.request.user)


class RouteDeleteView(LoginRequiredMixin, SuccessMessageMixin, DeleteView):
    template_name = 'routes/confirm_delete.html'
    success_url = reverse_lazy('route_list')
    success_message = 'Маршрут удалён.'

    def get_queryset(self):
        return catalog.editable_routes(self.request.user)


class RidePlanListView(LoginRequiredMixin, TemplateView):
    template_name = 'routes/plan_list.html'

    def get_context_data(self, **kwargs):
        form = PlanFilterForm(self.request.GET)
        status = form.cleaned_data['status'] if form.is_valid() else ''
        return super().get_context_data(
            form=form, plans=user_plans(self.request.user, status),
            summary=plan_summary(self.request.user), **kwargs,
        )


class RidePlanCreateView(LoginRequiredMixin, SuccessMessageMixin, CreateView):
    form_class = RidePlanForm
    template_name = 'routes/plan_form.html'
    success_url = reverse_lazy('plan_list')
    success_message = 'Поездка запланирована.'

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not hasattr(request.user, 'rider_profile'):
            target = urlencode({'next': request.get_full_path()})
            return redirect(f"{reverse_lazy('profile')}?{target}")
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        query = RouteSelectionForm(self.request.GET, user=self.request.user)
        if not query.is_valid():
            raise Http404('Маршрут не найден.')
        kwargs = super().get_form_kwargs()
        kwargs['initial']['planned_at'] = query.cleaned_data['departure']
        return {
            **kwargs, 'user': self.request.user,
            'selected_route': query.cleaned_data['route'],
        }

    def form_valid(self, form):
        form.instance.user = self.request.user
        return super().form_valid(form)


class OwnPlanMixin(LoginRequiredMixin, SuccessMessageMixin):
    success_url = reverse_lazy('plan_list')

    def get_queryset(self):
        return self.request.user.ride_plans.all()


class RidePlanUpdateView(OwnPlanMixin, UpdateView):
    form_class = RidePlanForm
    template_name = 'routes/plan_form.html'
    success_message = 'Изменения сохранены.'

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.request.user}

    def form_valid(self, form):
        self.object = save_plan_changes(form)
        messages.success(self.request, self.get_success_message(form.cleaned_data))
        return redirect(self.get_success_url())


class RidePlanDeleteView(OwnPlanMixin, DeleteView):
    template_name = 'routes/confirm_delete.html'
    success_message = 'План удалён.'


def analytics_dashboard(request):
    return render(request, 'routes/analytics.html', dashboard_context())


def difficulty_chart(request):
    return charts.difficulty_svg()


def top_comfort_chart(request):
    return charts.top_comfort_svg()


class RegisterView(SuccessMessageMixin, CreateView):
    form_class = RegisterForm
    template_name = 'registration/register.html'
    success_url = reverse_lazy('login')
    success_message = 'Аккаунт создан. Войдите, чтобы планировать поездки.'


class RiderProfileUpdateView(LoginRequiredMixin, FormView):
    form_class = RiderProfileForm
    template_name = 'routes/profile.html'
    success_url = reverse_lazy('profile')

    def get_form_kwargs(self):
        return {
            **super().get_form_kwargs(),
            'instance': getattr(self.request.user, 'rider_profile', None),
        }

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            next_url=self.next_url(), owned_routes=self.request.user.routes.all(), **kwargs,
        )

    def form_valid(self, form):
        save_profile(form, self.request.user)
        messages.success(self.request, 'Профиль сохранён.')
        return redirect(self.next_url() or self.success_url)

    def next_url(self):
        form = ProfileContinuationForm(self.request.GET)
        if form.is_valid():
            target = form.cleaned_data['next']
            if target.startswith('/plans/new/') and url_has_allowed_host_and_scheme(
                target, allowed_hosts={self.request.get_host()},
            ):
                return target
        return ''


@require_POST
def logout_view(request):
    return LogoutView.as_view()(request)
