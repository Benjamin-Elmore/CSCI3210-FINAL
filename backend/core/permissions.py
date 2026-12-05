"""Role gates for routes. Document access is not decided here; that is core.policy.
A refused role check is written to the audit log, so denied attempts on admin routes are visible."""

from rest_framework.permissions import BasePermission

from core.models import AuditLog


class RolePermission(BasePermission):
    def allows(self, user):
        raise NotImplementedError

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False  # DRF answers 403 "not authenticated"; nothing to attribute
        if self.allows(user):
            return True
        AuditLog.record(
            user, "role.denied", allowed=False, request=request, target_type="Route", target_id=request.path[:40]
        )
        return False


class IsLead(RolePermission):
    message = "Only Project Leads can do this."

    def allows(self, user):
        return user.is_lead


class IsSecurityOfficer(RolePermission):
    message = "Only Security Officers can do this."

    def allows(self, user):
        return user.is_security_officer


class CanViewMetrics(RolePermission):
    message = "Stats and the audit log are for Security Officers, not shared test logins."

    def allows(self, user):
        return user.can_view_metrics


class IsLeadOrSecurityOfficer(RolePermission):
    message = "Only Project Leads and Security Officers can do this."

    def allows(self, user):
        return user.is_lead or user.is_security_officer
