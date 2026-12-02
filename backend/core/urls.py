from django.urls import path, re_path

from core import auth_views, views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("auth/session/", auth_views.session, name="session"),
    path("auth/register/", auth_views.register, name="register"),
    path("auth/login/", auth_views.login_view, name="login"),
    path("auth/logout/", auth_views.logout_view, name="logout"),
    path("me/", auth_views.me, name="me"),
    re_path(r"^.*$", views.api_not_found),
]
