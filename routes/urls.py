from django.urls import path

from . import views

urlpatterns = [
    path('', views.RouteListView.as_view(), name='route_list'),
    path('routes/<int:pk>/', views.RouteDetailView.as_view(), name='route_detail'),
    path('routes/<int:pk>/refresh/', views.refresh_weather, name='refresh_weather'),
    path('routes/<int:pk>/chart/elevation.svg', views.elevation_chart, name='elevation_chart'),
    path('routes/<int:pk>/chart/comfort.svg', views.comfort_chart, name='comfort_chart'),
]
