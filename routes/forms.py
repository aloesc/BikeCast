from django import forms

from .models import DIFFICULTY_CHOICES, BikeType, Route, RoutePoint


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
