from django import forms

from .models import DIFFICULTY_CHOICES, BikeType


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
