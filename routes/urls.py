from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('', views.RouteListView.as_view(), name='route_list'),
    path("routes/new/", views.RouteCreateView.as_view(), name="route_create"),
    path("routes/<int:pk>/edit/", views.RouteUpdateView.as_view(), name="route_update"),
    path("routes/<int:pk>/delete/", views.RouteDeleteView.as_view(), name="route_delete"),
    path('routes/<int:pk>/', views.RouteDetailView.as_view(), name='route_detail'),
    path('routes/<int:pk>/refresh/', views.refresh_weather, name='refresh_weather'),
    path('routes/<int:pk>/chart/elevation.svg', views.elevation_chart, name='elevation_chart'),
    path('routes/<int:pk>/chart/comfort.svg', views.comfort_chart, name='comfort_chart'),
    path("plans/", views.RidePlanListView.as_view(), name="plan_list"),
    path("plans/new/", views.RidePlanCreateView.as_view(), name="plan_create"),
    path("plans/<int:pk>/edit/", views.RidePlanUpdateView.as_view(), name="plan_update"),
    path("plans/<int:pk>/delete/", views.RidePlanDeleteView.as_view(), name="plan_delete"),
    path("analytics/", views.analytics_dashboard, name="analytics"),
    path("analytics/chart/difficulty.svg", views.difficulty_chart, name="difficulty_chart"),
    path("analytics/chart/comfort.svg", views.top_comfort_chart, name="top_comfort_chart"),
    path("accounts/register/", views.RegisterView.as_view(), name="register"),
    path("accounts/login/", auth_views.LoginView.as_view(), name="login"),
    path("accounts/logout/", views.logout_view, name="logout"),
    path("profile/", views.RiderProfileUpdateView.as_view(), name="profile"),
]
