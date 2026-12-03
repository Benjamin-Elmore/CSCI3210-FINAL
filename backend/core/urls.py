from django.urls import path, re_path

from core import access_views, admin_views, auth_views, document_views, file_views, views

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
    path("documents/<int:pk>/files/", file_views.document_files, name="document_files"),
    path("documents/<int:pk>/files/<int:file_id>/", file_views.document_file, name="document_file"),
    path("documents/<int:pk>/files/<int:file_id>/content/", file_views.file_content, name="file_content"),
    path("read-ins/", access_views.read_ins, name="read_ins"),
    path("read-ins/<int:pk>/", access_views.read_in, name="read_in"),
    path("people/", access_views.people, name="people"),
    path("admin/users/", admin_views.users, name="admin_users"),
    path("admin/users/<int:pk>/", admin_views.user, name="admin_user"),
    path("admin/teams/", admin_views.teams, name="admin_teams"),
    path("admin/stats/", admin_views.stats, name="admin_stats"),
    path("admin/audit/", admin_views.audit, name="audit"),
    path("admin/audit/export.csv", admin_views.audit_export, name="audit_export"),
    re_path(r"^.*$", views.api_not_found),
]
