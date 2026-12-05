from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.middleware.csrf import get_token
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from core.demo import DEMO_PASSWORDS
from core.models import AuditLog
from core.serializers import LoginSerializer, MeSerializer, RegisterSerializer

# Same message for unknown user, wrong password and inactive account, so logins can't probe usernames.
INVALID_LOGIN = "Invalid username or password."


class AuthRateThrottle(SimpleRateThrottle):
    """5 attempts a minute per client IP, whether or not anyone is logged in."""

    scope = "auth"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


def enforce_csrf(request):
    # DRF only checks CSRF for logged-in users; login and register need it too (login CSRF).
    SessionAuthentication().enforce_csrf(request)


@api_view(["GET"])
@permission_classes([AllowAny])
def session(request):
    """Who is signed in (or null), and the CSRF cookie. Always 200, so a signed-out visit logs no error."""
    get_token(request)
    user = request.user if request.user.is_authenticated else None
    return Response({"user": MeSerializer(user).data if user else None})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthRateThrottle])
def register(request):
    enforce_csrf(request)
    serializer = RegisterSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.save()
    login(request, user)
    AuditLog.record(user, "auth.register", target=user, request=request)
    return Response(MeSerializer(user).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthRateThrottle])
def login_view(request):
    enforce_csrf(request)
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    username = serializer.validated_data["username"]
    password = serializer.validated_data["password"]
    user = authenticate(request._request, username=username, password=password)
    if user is None or (not settings.DEBUG and password in DEMO_PASSWORDS):
        # Name the account on failed tries only for the shared test logins, so other usernames are not stored.
        tracked = username in settings.TRACKED_ACCOUNTS
        AuditLog.record(
            None, "auth.login", allowed=False, request=request,
            target_type="User" if tracked else "", target_id=username if tracked else "",
        )
        return Response({"detail": INVALID_LOGIN}, status=status.HTTP_400_BAD_REQUEST)
    login(request, user)  # also rotates the session key and CSRF token
    AuditLog.record(user, "auth.login", target=user, request=request)
    return Response(MeSerializer(user).data)


@api_view(["POST"])
@permission_classes([AllowAny])
def logout_view(request):
    enforce_csrf(request)
    if request.user.is_authenticated:
        AuditLog.record(request.user, "auth.logout", target=request.user, request=request)
    logout(request)  # flushes the session; the session cookie is deleted on the response
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def me(request):
    if request.method == "PATCH":
        serializer = MeSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        AuditLog.record(request.user, "profile.update", target=request.user, request=request)
    return Response(MeSerializer(request.user).data)
