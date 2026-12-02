from django.urls import path, re_path

from core import views

urlpatterns = [
    path("health/", views.health, name="health"),
    re_path(r"^.*$", views.api_not_found),
]
