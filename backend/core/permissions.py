"""Role gates for routes. Document access is not decided here; that is core.policy."""

from rest_framework.permissions import BasePermission


class IsLead(BasePermission):
    message = "Only Project Leads can do this."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_lead)


class IsSecurityOfficer(BasePermission):
    message = "Only Security Officers can do this."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_security_officer)


class IsLeadOrSecurityOfficer(BasePermission):
    message = "Only Project Leads and Security Officers can do this."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and (user.is_lead or user.is_security_officer))
