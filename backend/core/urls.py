from django.urls import path, re_path

from core import auth_views, document_views, views

urlpatterns = [
    path("health/", views.health, name="health"),
    path("auth/session/", auth_views.session, name="session"),
    path("auth/register/", auth_views.register, name="register"),
    path("auth/login/", auth_views.login_view, name="login"),
    path("auth/logout/", auth_views.logout_view, name="logout"),
    path("me/", auth_views.me, name="me"),
    path("projects/", document_views.projects, name="projects"),
    path("documents/", document_views.documents, name="documents"),
    path("documents/<int:pk>/", document_views.document, name="document"),
    path("documents/<int:pk>/revisions/", document_views.revisions, name="revisions"),
    path("documents/<int:pk>/revisions/<int:number>/", document_views.revision, name="revision"),
    path(
        "documents/<int:pk>/revisions/<int:number>/restore/", document_views.restore_revision, name="restore_revision"
    ),
    re_path(r"^.*$", views.api_not_found),
]
