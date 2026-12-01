from django.contrib import admin

from .models import BikeType, RidePlan, RiderProfile, Route, RoutePoint, WeatherSnapshot


class RoutePointInline(admin.TabularInline):
    model = RoutePoint
    extra = 0


@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ('name', 'city', 'difficulty', 'distance_km', 'is_public')
    search_fields = ('name', 'city', 'created_by__username')
    list_filter = ('city', 'difficulty', 'is_public', 'bike_types')
    readonly_fields = ('difficulty', 'created_at', 'updated_at')
    inlines = [RoutePointInline]
    actions = ['recalculate_difficulty']

    @admin.action(description='Пересчитать сложность')
    def recalculate_difficulty(self, request, queryset):
        for route in queryset:
            route.save(update_fields=['difficulty'])


@admin.register(RoutePoint)
class RoutePointAdmin(admin.ModelAdmin):
    list_display = ('route', 'order', 'latitude', 'longitude', 'elevation_m')
    search_fields = ('route__name', 'route__city')
    list_filter = ('route__city',)


@admin.register(BikeType)
class BikeTypeAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug')
    search_fields = ('name', 'slug')
    list_filter = ('name',)


@admin.register(WeatherSnapshot)
class WeatherSnapshotAdmin(admin.ModelAdmin):
    list_display = ('route', 'forecast_time', 'temperature_c', 'comfort_score')
    search_fields = ('route__name', 'route__city')
    list_filter = ('forecast_time', 'route__city')
    readonly_fields = ('comfort_score',)


@admin.register(RidePlan)
class RidePlanAdmin(admin.ModelAdmin):
    list_display = ('user', 'route', 'planned_at', 'status')
    search_fields = ('user__username', 'route__name')
    list_filter = ('status', 'planned_at')
    readonly_fields = ('estimated_duration_min', 'estimated_calories', 'comfort_score')


@admin.register(RiderProfile)
class RiderProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'weight_kg', 'fitness_level', 'max_wind_kmh')
    search_fields = ('user__username',)
    list_filter = ('fitness_level',)
