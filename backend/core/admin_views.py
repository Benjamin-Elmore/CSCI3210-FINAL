"""Security Officer tools: the user list (role, clearance, teams) and the audit log with CSV export (feature 15)."""

import csv
from datetime import UTC, datetime, time, timedelta

from django.db import transaction
from django.db.models import Prefetch, Q
from django.http import StreamingHttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from core.models import AuditLog, ReadIn, Team, User
from core.permissions import IsSecurityOfficer
from core.serializers import AdminUserSerializer, AdminUserUpdateSerializer, AuditLogSerializer

AUDIT_PAGE_SIZE = 50


def users_queryset():
    now = timezone.now()
    active = (
        ReadIn.objects.filter(status=ReadIn.Status.ACTIVE)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .select_related("project")
        .order_by("project__code")
    )
    return User.objects.order_by("username").prefetch_related(
        Prefetch("teams", queryset=Team.objects.select_related("project")),
        Prefetch("read_ins", queryset=active, to_attr="active_read_in_list"),
    )


@api_view(["GET"])
@permission_classes([IsSecurityOfficer])
def users(request):
    return Response(AdminUserSerializer(users_queryset(), many=True).data)


@api_view(["PATCH"])
@permission_classes([IsSecurityOfficer])
def user(request, pk):
    officer = request.user
    person = User.objects.filter(pk=pk).first()
    if person is None:
        raise NotFound()
    if person == officer:
        # Separation of duties: nobody raises their own clearance or changes their own access.
        AuditLog.record(officer, "user.update", target=person, allowed=False, request=request)
        return Response(
            {"detail": "You can't change your own role, clearance or teams. Ask another Security Officer."},
            status=status.HTTP_403_FORBIDDEN,
        )
    serializer = AdminUserUpdateSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    with transaction.atomic():
        for field in ("role", "clearance"):
            if field in data:
                setattr(person, field, data[field])
        person.save(update_fields=["role", "clearance"])
        if "teams" in data:
            person.teams.set(data["teams"])
    AuditLog.record(officer, "user.update", target=person, request=request)
    return Response(AdminUserSerializer(users_queryset().get(pk=person.pk)).data)


@api_view(["GET"])
@permission_classes([IsSecurityOfficer])
def teams(request):
    return Response([{"id": t.id, "name": t.name} for t in Team.objects.select_related("project")])


def parse_day(value, field, errors):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        errors[field] = ["Use a date like 2026-12-01."]
        return None


def filtered_audit(params):
    """Apply the audit filters. Returns (queryset, errors)."""
    qs = AuditLog.objects.select_related("actor")
    errors = {}
    if actor := params.get("actor", "").strip():
        qs = qs.filter(actor__username__iexact=actor)
    if action := params.get("action", "").strip():
        qs = qs.filter(action=action)
    if allowed := params.get("allowed", ""):
        if allowed not in ("true", "false"):
            errors["allowed"] = ["Use true or false."]
        else:
            qs = qs.filter(allowed=allowed == "true")
    tz = timezone.get_current_timezone()
    if since := params.get("from", ""):
        day = parse_day(since, "from", errors)
        if day:
            qs = qs.filter(created_at__gte=datetime.combine(day, time.min, tz))
    if until := params.get("to", ""):
        day = parse_day(until, "to", errors)
        if day:
            qs = qs.filter(created_at__lt=datetime.combine(day + timedelta(days=1), time.min, tz))
    return qs, errors


@api_view(["GET"])
@permission_classes([IsSecurityOfficer])
def audit(request):
    qs, errors = filtered_audit(request.query_params)
    page_param = request.query_params.get("page", "1")
    if not page_param.isdigit() or int(page_param) < 1:
        errors["page"] = ["Page must be a positive number."]
    if errors:
        return Response(errors, status=status.HTTP_400_BAD_REQUEST)
    count = qs.count()
    pages = max(1, -(-count // AUDIT_PAGE_SIZE))
    page = min(int(page_param), pages)
    rows = qs[(page - 1) * AUDIT_PAGE_SIZE : page * AUDIT_PAGE_SIZE]
    actions = sorted(AuditLog.objects.values_list("action", flat=True).distinct())
    return Response(
        {
            "count": count,
            "page": page,
            "pages": pages,
            "actions": actions,
            "results": AuditLogSerializer(rows, many=True).data,
        }
    )


def csv_cell(value):
    """Stop spreadsheet formula injection: a cell starting with = + - @ (or a tab/CR) is prefixed with '."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


class Echo:
    def write(self, value):
        return value


@api_view(["GET"])
@permission_classes([IsSecurityOfficer])
def audit_export(request):
    qs, errors = filtered_audit(request.query_params)
    if errors:
        return Response(errors, status=status.HTTP_400_BAD_REQUEST)
    AuditLog.record(request.user, "audit.export", request=request, target_type="AuditLog")
    writer = csv.writer(Echo())

    def rows():
        yield writer.writerow(["time_utc", "actor", "action", "target_type", "target_id", "result", "ip"])
        for entry in qs.iterator(chunk_size=500):
            yield writer.writerow(
                [
                    csv_cell(entry.created_at.astimezone(UTC).isoformat(timespec="seconds")),
                    csv_cell(entry.actor.username if entry.actor else ""),
                    csv_cell(entry.action),
                    csv_cell(entry.target_type),
                    csv_cell(entry.target_id),
                    "allowed" if entry.allowed else "denied",
                    csv_cell(entry.ip),
                ]
            )

    stamp = timezone.now().strftime("%Y%m%d-%H%M")
    response = StreamingHttpResponse(rows(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="compartment-audit-{stamp}.csv"'
    response["Cache-Control"] = "no-store"
    return response
