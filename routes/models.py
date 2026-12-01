from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from .services import calculations


DIFFICULTY_CHOICES = [
    ('easy', 'Лёгкая'), ('medium', 'Средняя'), ('hard', 'Высокая'),
]
FITNESS_CHOICES = [
    ('low', 'Низкий'), ('medium', 'Средний'), ('high', 'Высокий'),
]
STATUS_CHOICES = [
    ('planned', 'Запланирована'), ('done', 'Выполнена'), ('cancelled', 'Отменена'),
]


class BikeType(models.Model):
    name = models.CharField('Название', max_length=50, unique=True)
    slug = models.SlugField(unique=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'тип велосипеда'
        verbose_name_plural = 'типы велосипедов'

    def __str__(self):
        return self.name


class Route(models.Model):
    name = models.CharField('Название', max_length=120)
    city = models.CharField('Город', max_length=80, db_index=True)
    description = models.TextField('Описание', blank=True)
    distance_km = models.DecimalField(
        'Дистанция, км', max_digits=5, decimal_places=1,
        validators=[MinValueValidator(Decimal('0.5'))],
    )
    elevation_gain_m = models.PositiveIntegerField('Набор высоты, м', default=0)
    bike_types = models.ManyToManyField(
        BikeType, verbose_name='Типы велосипедов', related_name='routes', blank=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='routes',
    )
    is_public = models.BooleanField('Публичный маршрут', default=True)
    difficulty = models.CharField(
        max_length=10, choices=DIFFICULTY_CHOICES, editable=False, db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['city', 'name']

    @property
    def difficulty_index(self):
        return calculations.difficulty_index(self.distance_km, self.elevation_gain_m)

    def save(self, *args, **kwargs):
        self.difficulty = calculations.route_difficulty(self.difficulty_index)
        if kwargs.get('update_fields'):
            kwargs['update_fields'] = set(kwargs['update_fields']) | {'difficulty'}
        return super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.city}: {self.name}'


class RoutePoint(models.Model):
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name='points')
    order = models.PositiveSmallIntegerField('Порядок')
    latitude = models.DecimalField(
        'Широта', max_digits=9, decimal_places=6,
        validators=[MinValueValidator(-90), MaxValueValidator(90)],
    )
    longitude = models.DecimalField(
        'Долгота', max_digits=9, decimal_places=6,
        validators=[MinValueValidator(-180), MaxValueValidator(180)],
    )
    elevation_m = models.IntegerField('Высота, м', default=0)

    class Meta:
        ordering = ['route', 'order']
        unique_together = ('route', 'order')

    def __str__(self):
        return f'{self.route.name} #{self.order}'


class WeatherSnapshot(models.Model):
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name='weather')
    forecast_time = models.DateTimeField(db_index=True)
    temperature_c = models.DecimalField(max_digits=4, decimal_places=1)
    wind_speed_kmh = models.DecimalField(max_digits=4, decimal_places=1)
    precipitation_mm = models.DecimalField(max_digits=4, decimal_places=1)
    humidity = models.SmallIntegerField()
    cloud_cover = models.SmallIntegerField(default=0)
    weather_code = models.SmallIntegerField(null=True, blank=True)
    is_demo = models.BooleanField(default=False, editable=False)
    comfort_score = models.DecimalField(max_digits=4, decimal_places=1, editable=False)
    fetched_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['forecast_time']
        unique_together = ('route', 'forecast_time')
        indexes = [models.Index(fields=['route', 'forecast_time'])]

    def clean(self):
        errors = {}
        for field in ('humidity', 'cloud_cover'):
            value = getattr(self, field)
            if value is not None and not 0 <= value <= 100:
                errors[field] = 'Укажите значение от 0 до 100.'
        for field in ('wind_speed_kmh', 'precipitation_mm'):
            value = getattr(self, field)
            if value is not None and value < 0:
                errors[field] = 'Укажите неотрицательное значение.'
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.comfort_score = calculations.comfort_score(
            self.temperature_c, self.wind_speed_kmh, self.precipitation_mm,
            self.humidity, self.cloud_cover,
        )
        if kwargs.get('update_fields'):
            kwargs['update_fields'] = set(kwargs['update_fields']) | {'comfort_score'}
        return super().save(*args, **kwargs)

    @property
    def comfort_label(self):
        return calculations.comfort_label(self.comfort_score)


class RiderProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='rider_profile',
    )
    weight_kg = models.DecimalField(
        'Вес, кг', max_digits=5, decimal_places=1, default=75,
        validators=[MinValueValidator(30), MaxValueValidator(200)],
    )
    fitness_level = models.CharField(
        'Подготовка', max_length=6, choices=FITNESS_CHOICES, default='medium',
    )
    max_wind_kmh = models.PositiveSmallIntegerField(
        'Допустимый ветер, км/ч', default=25,
        validators=[MinValueValidator(5), MaxValueValidator(80)],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Профиль {self.user.username}'


class RidePlan(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ride_plans',
    )
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name='plans')
    planned_at = models.DateTimeField('Время выезда')
    target_pace_kmh = models.DecimalField(
        'Темп, км/ч', max_digits=4, decimal_places=1,
        validators=[MinValueValidator(8), MaxValueValidator(35)],
    )
    status = models.CharField(
        'Статус', max_length=9, choices=STATUS_CHOICES, default='planned',
    )
    estimated_duration_min = models.PositiveIntegerField(editable=False)
    estimated_calories = models.PositiveIntegerField(editable=False)
    comfort_score = models.DecimalField(
        max_digits=4, decimal_places=1, null=True, blank=True, editable=False,
    )
    note = models.TextField('Заметка', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-planned_at']
        indexes = [models.Index(fields=['user', 'status'])]

    def save(self, *args, **kwargs):
        if self._state.adding:
            (self.estimated_duration_min, self.estimated_calories,
             self.comfort_score) = calculations.ride_estimates(self)
        return super().save(*args, **kwargs)
