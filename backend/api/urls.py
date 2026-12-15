from django.urls import path
from .views import calculate_routes, health

urlpatterns = [
    path("health/", health, name="health"),
    path("routes/", calculate_routes, name="calculate-routes"),
]
