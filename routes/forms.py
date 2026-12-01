from datetime import timedelta

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone

from .models import (
    DIFFICULTY_CHOICES, STATUS_CHOICES, BikeType, RidePlan, RiderProfile, Route,
    RoutePoint,
)
from .services.catalog import visible_routes
from .services.profiles import register_rider


class CatalogFilterForm(forms.Form):
    city = forms.CharField(label='Город', max_length=80, required=False)
    difficulty = forms.ChoiceField(
        label='Сложность', choices=[('', 'Любая'), *DIFFICULTY_CHOICES], required=False,
    )
    bike_type = forms.ModelChoiceField(
        label='Велосипед', queryset=BikeType.objects.all(), required=False,
        empty_label='Любой',
    )
    sort = forms.ChoiceField(label='Сортировка', required=False, choices=[
        ('', 'По городу и названию'), ('distance', 'Дистанция ↑'),
        ('-distance', 'Дистанция ↓'), ('elevation', 'Набор высоты ↑'),
        ('-elevation', 'Набор высоты ↓'),
    ])


class RouteForm(forms.ModelForm):
    class Meta:

        model = Route
        fields = ['name', 'city', 'description', 'distance_km', 'elevation_gain_m',
                  'bike_types', 'is_public']
        widgets = {'bike_types': forms.CheckboxSelectMultiple}

    def clean(self):
        data = super().clean()
        distance = data.get('distance_km')
        if distance is not None and distance < 0.5:
            self.add_error('distance_km', 'Минимальная дистанция — 0,5 км.')
        if data.get('elevation_gain_m', 0) > 5000:
            self.add_error('elevation_gain_m', 'Набор высоты не может превышать 5000 м.')
        return data


class RoutePointForm(forms.ModelForm):
    def validate_unique(self):
        # The formset checks uniqueness against the final set of orders.
        pass


class BaseRoutePointFormSet(forms.BaseInlineFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        points = sorted(
            (form.cleaned_data for form in self.forms
             if form.cleaned_data and not form.cleaned_data.get('DELETE')),
            key=lambda point: point['order'],
        )
        if points:
            origin = points[0]
            for point in points[1:]:
                if any(abs(point[axis] - origin[axis]) > 5
                       for axis in ('latitude', 'longitude')):
                    raise forms.ValidationError(
                        'Координаты должны быть в пределах 5° от первой точки.',
                    )

RoutePointFormSet = forms.inlineformset_factory(
    Route, RoutePoint, form=RoutePointForm, formset=BaseRoutePointFormSet,
    fields=['order', 'latitude', 'longitude', 'elevation_m'],
    extra=1, min_num=2, validate_min=True,
)


class PlanFilterForm(forms.Form):
    status = forms.ChoiceField(
        label='Статус', choices=[('', 'Все'), *STATUS_CHOICES], required=False,
    )


class RouteSelectionForm(forms.Form):
    departure = forms.DateTimeField(required=False, input_formats=['%Y-%m-%dT%H:%M'])
    route = forms.ModelChoiceField(queryset=Route.objects.none(), required=False)

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['route'].queryset = visible_routes(user)


class RidePlanForm(forms.ModelForm):
    planned_at = forms.DateTimeField(
        label='Время выезда (МСК)', input_formats=['%Y-%m-%dT%H:%M'],
        widget=forms.DateTimeInput(format='%Y-%m-%dT%H:%M',
                                   attrs={'type': 'datetime-local'}),
    )

    class Meta:
        model = RidePlan
        fields = ['route', 'planned_at', 'target_pace_kmh', 'status', 'note']

    def __init__(self, *args, user=None, selected_route=None, **kwargs):
        super().__init__(*args, **kwargs)
        route = self.fields['route']
        route.label = 'Маршрут'
        route.queryset = visible_routes(user) if user is not None else Route.objects.all()
        self.selected_route = selected_route
        if self.instance.pk:
            route.queryset = Route.objects.filter(pk=self.instance.route_id)
            route.disabled = True
            route.widget = forms.HiddenInput()
        elif selected_route is not None:
            route.initial = selected_route
            route.disabled = True
            route.widget = forms.HiddenInput()

    def clean_planned_at(self):
        planned_at = self.cleaned_data['planned_at']
        if self.instance.pk and planned_at == self.instance.planned_at.replace(
            second=0, microsecond=0,
        ):
            return self.instance.planned_at
        if planned_at < timezone.now() - timedelta(minutes=5):
            raise forms.ValidationError('Укажите время выезда в будущем.')
        return planned_at


class RiderProfileForm(forms.ModelForm):
    class Meta:
        model = RiderProfile
        fields = ['weight_kg', 'fitness_level', 'max_wind_kmh']


class RegisterForm(UserCreationForm):
    def save(self, commit=True):
        if commit:
            return register_rider(self)
        return super().save(commit=False)


class ProfileContinuationForm(forms.Form):
    next = forms.CharField(required=False, max_length=2048)
