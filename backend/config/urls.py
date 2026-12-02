from django.urls import include, path, re_path

from core import views

urlpatterns = [
    path("api/", include("core.urls")),
    # Every other path that isn't a static file is a client-side route: serve the SPA shell.
    re_path(r"^(?!api/|static/).*$", views.spa, name="spa"),
]
