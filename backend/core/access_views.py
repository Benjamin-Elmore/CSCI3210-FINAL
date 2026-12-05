"""Read-in management (feature 14). A Project Lead requests read-ins to projects they lead;
a Security Officer approves, revokes or sets an expiry. Nobody acts on their own read-ins."""

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from core import policy
from core.models import AuditLog, Project, ReadIn, User
from core.permissions import IsLeadOrSecurityOfficer, IsSecurityOfficer
from core.serializers import ReadInRequestSerializer, ReadInSerializer, ReadInUpdateSerializer

OWN_READ_IN = "You can't approve, revoke or change your own read-ins."
SHARED_LOGIN_SO = "Shared test logins can't change a Security Officer's account or read-ins."


def led_projects(user):
    """Projects a Lead may request read-ins for: the ones they are read into themselves."""
    return Project.objects.filter(pk__in=policy.active_read_ins(user).values("project_id"))


def scoped_read_ins(user):
    qs = ReadIn.objects.select_related("user", "project", "requested_by", "approved_by")
    return qs if user.is_security_officer else qs.filter(project__in=led_projects(user))


@api_view(["GET", "POST"])
@permission_classes([IsLeadOrSecurityOfficer])
def read_ins(request):
    if request.method == "POST":
        return request_read_in(request)
    qs = scoped_read_ins(request.user)
    wanted = request.query_params.get("status", "")
    if wanted:
        if wanted not in ReadIn.Status.values:
            return Response({"status": ["Unknown status."]}, status=status.HTTP_400_BAD_REQUEST)
        qs = qs.filter(status=wanted)
    return Response(ReadInSerializer(qs, many=True).data)


def request_read_in(request):
    lead = request.user
    if not lead.is_lead:
        AuditLog.record(lead, "readin.request", allowed=False, request=request)
        return Response({"detail": "Only Project Leads request read-ins."}, status=status.HTTP_403_FORBIDDEN)
    serializer = ReadInRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data

    project = led_projects(lead).filter(code=data["project"].upper()).first()
    if project is None:
        AuditLog.record(lead, "readin.request", allowed=False, request=request)
        return Response({"project": ["Pick a project you lead."]}, status=status.HTTP_400_BAD_REQUEST)
    person = User.objects.filter(username__iexact=data["username"], is_active=True).first()
    if person is None:
        return Response({"username": ["No active account with that username."]}, status=status.HTTP_400_BAD_REQUEST)
    if person == lead:
        return Response({"username": ["You can't request a read-in for yourself."]}, status=status.HTTP_400_BAD_REQUEST)
    duplicate = {"username": [f"{person.username} already has an open read-in to {project.code}."]}
    if ReadIn.objects.filter(user=person, project=project, status__in=["requested", "active"]).exists():
        return Response(duplicate, status=status.HTTP_400_BAD_REQUEST)
    try:
        with transaction.atomic():
            read_in = ReadIn.objects.create(user=person, project=project, requested_by=lead)
    except IntegrityError:  # two requests at once: the database constraint keeps only one
        return Response(duplicate, status=status.HTTP_400_BAD_REQUEST)
    AuditLog.record(lead, "readin.request", target=read_in, request=request)
    return Response(ReadInSerializer(read_in).data, status=status.HTTP_201_CREATED)


@api_view(["PATCH"])
@permission_classes([IsSecurityOfficer])
def read_in(request, pk):
    officer = request.user
    item = scoped_read_ins(officer).filter(pk=pk).first()
    if item is None:
        raise NotFound()
    serializer = ReadInUpdateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    action = serializer.validated_data["action"]
    expires_at = serializer.validated_data.get("expires_at")
    audit_action = f"readin.{'expiry' if action == 'set_expiry' else action}"

    if item.user_id == officer.id:
        AuditLog.record(officer, audit_action, target=item, allowed=False, request=request)
        return Response({"detail": OWN_READ_IN}, status=status.HTTP_403_FORBIDDEN)
    if officer.is_test_login and item.user.is_security_officer:
        AuditLog.record(officer, audit_action, target=item, allowed=False, request=request)
        return Response({"detail": SHARED_LOGIN_SO}, status=status.HTTP_403_FORBIDDEN)

    now = timezone.now()
    if action == "approve":
        if item.status != ReadIn.Status.REQUESTED:
            return conflict("Only requested read-ins can be approved.")
        item.status = ReadIn.Status.ACTIVE
        item.approved_by = officer
        item.approved_at = now
        item.expires_at = expires_at
    elif action == "revoke":
        # Revoking a request denies it; revoking an active read-in ends it. Either way it is history now.
        if item.status == ReadIn.Status.REVOKED:
            return conflict("This read-in is already revoked.")
        item.status = ReadIn.Status.REVOKED
        item.revoked_at = now
    else:
        if item.status != ReadIn.Status.ACTIVE:
            return conflict("Only active read-ins have an expiry.")
        item.expires_at = expires_at
    item.save()
    AuditLog.record(officer, audit_action, target=item, request=request)
    return Response(ReadInSerializer(item).data)


def conflict(message):
    return Response({"detail": message}, status=status.HTTP_409_CONFLICT)


@api_view(["GET"])
@permission_classes([IsLeadOrSecurityOfficer])
def people(request):
    """Usernames for the read-in request form. Only names: no roles, clearances or read-ins."""
    names = User.objects.filter(is_active=True).order_by("username").values_list("username", flat=True)
    return Response(list(names))
