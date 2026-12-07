from django.conf import settings
from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from core.authentication import issue_token, revoke_token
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


def signed_in(user, request, status_code=status.HTTP_200_OK):
    """The new token (the page keeps it and sends it as "Authorization: Bearer <token>") and the profile."""
    return Response({"token": issue_token(user), "user": MeSerializer(user).data}, status=status_code)


@api_view(["GET"])
@permission_classes([AllowAny])
def session(request):
    """Who the token belongs to, or null. Always 200 for no token, so a signed-out visit logs no error;
    an expired token is a 401, which tells the page to forget it."""
    user = request.user if request.user.is_authenticated else None
    return Response({"user": MeSerializer(user).data if user else None})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthRateThrottle])
def register(request):
    serializer = RegisterSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = serializer.save()
    AuditLog.record(user, "auth.register", target=user, request=request)
    return signed_in(user, request, status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([AuthRateThrottle])
def login_view(request):
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    username = serializer.validated_data["username"]
    password = serializer.validated_data["password"]
    user = authenticate(request._request, username=username, password=password)
    if user is None or (not settings.DEBUG and password in DEMO_PASSWORDS):
        AuditLog.record(None, "auth.login", allowed=False, request=request)
        return Response({"detail": INVALID_LOGIN}, status=status.HTTP_400_BAD_REQUEST)
    AuditLog.record(user, "auth.login", target=user, request=request)
    return signed_in(user, request)


@api_view(["POST"])
@permission_classes([AllowAny])
def logout_view(request):
    if request.user.is_authenticated:
        AuditLog.record(request.user, "auth.logout", target=request.user, request=request)
        revoke_token(request.auth)  # this sign-in only; the same login elsewhere stays signed in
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
