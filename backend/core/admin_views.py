"""Security Officer tools: the user list (role, clearance, teams), account and sign-in stats, and the audit log
with CSV export (feature 15)."""

import csv
from datetime import UTC, datetime, time, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.db.models.functions import TruncDate
from django.http import StreamingHttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from core.geo import location_for
from core.models import AuditLog, Clearance, ReadIn, Role, Team, User, browser_label
from core.permissions import CanViewMetrics, IsSecurityOfficer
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


SHARED_LOGIN_SO = "Shared test logins can't change a Security Officer's account or read-ins."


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
    if officer.is_test_login and person.is_security_officer:
        AuditLog.record(officer, "user.update", target=person, allowed=False, request=request)
        return Response({"detail": SHARED_LOGIN_SO}, status=status.HTTP_403_FORBIDDEN)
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
    first = last = None
    if since := params.get("from", ""):
        first = parse_day(since, "from", errors)
        if first:
            qs = qs.filter(created_at__gte=datetime.combine(first, time.min, tz))
    if until := params.get("to", ""):
        last = parse_day(until, "to", errors)
        if last:
            qs = qs.filter(created_at__lt=datetime.combine(last + timedelta(days=1), time.min, tz))
    if first and last and first > last:
        errors["to"] = ["'To' must be on or after 'From'."]
    return qs, errors


@api_view(["GET"])
@permission_classes([CanViewMetrics])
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
@permission_classes([CanViewMetrics])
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


STATS_WINDOWS = (7, 30, 90)


@api_view(["GET"])
@permission_classes([CanViewMetrics])
def stats(request):
    """Account numbers plus sign-in and sign-up counts per UTC day, all from User rows and the audit log."""
    days_param = request.query_params.get("days", "30")
    if not days_param.isdigit() or int(days_param) not in STATS_WINDOWS:
        return Response({"days": [f"Pick one of {', '.join(map(str, STATS_WINDOWS))}."]}, status=400)
    days = int(days_param)
    now = timezone.now()
    today = now.astimezone(UTC).date()
    first_day = today - timedelta(days=days - 1)
    since = datetime.combine(first_day, time.min, tzinfo=UTC)

    people = User.objects.all()
    role_counts = dict(people.values_list("role").annotate(n=Count("id")))
    clearance_counts = dict(people.values_list("clearance").annotate(n=Count("id")))
    accounts = {
        "total": people.count(),
        "active": people.filter(is_active=True).count(),
        "inactive": people.filter(is_active=False).count(),
        "new_in_window": people.filter(date_joined__gte=since).count(),
        "signed_in_7d": people.filter(last_login__gte=now - timedelta(days=7)).count(),
        "signed_in_30d": people.filter(last_login__gte=now - timedelta(days=30)).count(),
        "never_signed_in": people.filter(last_login__isnull=True).count(),
        "by_role": [{"value": v, "label": label, "count": role_counts.get(v, 0)} for v, label in Role.choices],
        "by_clearance": [
            {"value": v, "label": label, "count": clearance_counts.get(v, 0)} for v, label in Clearance.choices
        ],
    }

    events = AuditLog.objects.filter(action__in=("auth.login", "auth.register"), created_at__gte=since)
    per_day = (
        events.annotate(day=TruncDate("created_at", tzinfo=UTC))
        .values("day")
        .annotate(
            logins=Count("id", filter=Q(action="auth.login", allowed=True)),
            failed=Count("id", filter=Q(action="auth.login", allowed=False)),
            registrations=Count("id", filter=Q(action="auth.register")),
        )
    )
    by_day = {row["day"]: row for row in per_day}
    daily = []
    for offset in range(days):
        day = first_day + timedelta(days=offset)
        row = by_day.get(day, {})
        daily.append(
            {
                "date": day.isoformat(),
                "logins": row.get("logins", 0),
                "failed": row.get("failed", 0),
                "registrations": row.get("registrations", 0),
            }
        )
    logins = events.filter(action="auth.login", allowed=True)
    activity = {
        "logins": sum(d["logins"] for d in daily),
        "failed_logins": sum(d["failed"] for d in daily),
        "registrations": sum(d["registrations"] for d in daily),
        "unique_users": logins.values("actor").distinct().count(),
        "daily": list(reversed(daily)),  # newest first
    }
    recent = [
        {"username": e.actor.username if e.actor else None, "action": e.action, "created_at": e.created_at}
        for e in events.filter(allowed=True).select_related("actor")[:10]
    ]
    tracked_names = settings.TRACKED_ACCOUNTS
    tracked_events = (
        events.filter(action="auth.login")
        .filter(Q(actor__username__in=tracked_names) | Q(actor__isnull=True, target_id__in=tracked_names))
        .select_related("actor")[:100]
    )
    tracked = {
        "accounts": tracked_names,
        "events": [
            {
                "username": e.actor.username if e.actor else e.target_id,
                "allowed": e.allowed,
                "created_at": e.created_at,
                "ip": e.ip,
                "location": location_for(e.ip),
                "browser": browser_label(e.user_agent),
            }
            for e in tracked_events
        ],
    }
    return Response(
        {
            "days": days, "windows": STATS_WINDOWS, "accounts": accounts, "activity": activity,
            "recent": recent, "tracked": tracked,
        }
    )
