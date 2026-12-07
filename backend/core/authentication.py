"""Sign-in for a frontend on another origin (GitHub Pages) talking to this API (Render).

A browser won't reliably send a cookie from one site to another, so sign-in issues a bearer token instead.
The page sends it in the Authorization header; a cross-site page can't make the browser add that header,
which is why the API needs no CSRF token. File previews use short-lived signed links (see sign_file_link):
an <img> or <iframe> can't send a header, so the link itself carries proof of who asked for it.
"""

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.utils import timezone
from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication, get_authorization_header

from core.models import ApiToken, User

KEYWORD = "Bearer"
FILE_LINK_SALT = "core.file-link"


def _hash(key):
    return hashlib.sha256(key.encode()).hexdigest()


def issue_token(user):
    """A new random key for this sign-in. Returns the raw key; only its hash is saved."""
    key = secrets.token_urlsafe(32)
    now = timezone.now()
    ApiToken.objects.filter(user=user, expires_at__lte=now).delete()  # tidy this user's old ones
    expires_at = now + timedelta(seconds=settings.TOKEN_TTL_SECONDS)
    ApiToken.objects.create(user=user, key_hash=_hash(key), expires_at=expires_at)
    return key


def revoke_token(token):
    if isinstance(token, ApiToken):
        token.delete()


class BearerTokenAuthentication(BaseAuthentication):
    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != KEYWORD.lower().encode():
            return None
        if len(parts) != 2:
            raise exceptions.AuthenticationFailed("Invalid sign-in token.")
        try:
            key = parts[1].decode()
        except UnicodeError as exc:
            raise exceptions.AuthenticationFailed("Invalid sign-in token.") from exc
        token = ApiToken.objects.select_related("user").filter(key_hash=_hash(key)).first()
        if token is None or token.expires_at <= timezone.now() or not token.user.is_active:
            raise exceptions.AuthenticationFailed("Your session ended. Sign in again.")
        return token.user, token

    def authenticate_header(self, request):
        return KEYWORD  # makes DRF answer 401 (not 403) when sign-in is missing or expired


def sign_file_link(user, doc_id, file_id):
    """A value for ?sig= that lets this user fetch this one file for FILE_LINK_TTL_SECONDS."""
    return signing.TimestampSigner(salt=FILE_LINK_SALT).sign_object({"u": user.pk, "d": int(doc_id), "f": int(file_id)})


class SignedFileLinkAuthentication(BaseAuthentication):
    """Only on the file-content route. The signature names the user, document and file; the view still
    runs the access rule for that user, so a link stops working as soon as their access does."""

    def authenticate(self, request):
        sig = request.query_params.get("sig")
        if not sig:
            return None
        try:
            signer = signing.TimestampSigner(salt=FILE_LINK_SALT)
            data = signer.unsign_object(sig, max_age=settings.FILE_LINK_TTL_SECONDS)
        except signing.SignatureExpired as exc:
            raise exceptions.AuthenticationFailed("This file link has expired. Reload the page.") from exc
        except signing.BadSignature as exc:
            raise exceptions.AuthenticationFailed("Invalid file link.") from exc
        kwargs = request.parser_context.get("kwargs", {}) if request.parser_context else {}
        if str(data.get("d")) != str(kwargs.get("pk")) or str(data.get("f")) != str(kwargs.get("file_id")):
            raise exceptions.AuthenticationFailed("Invalid file link.")
        user = User.objects.filter(pk=data.get("u"), is_active=True).first()
        if user is None:
            raise exceptions.AuthenticationFailed("Invalid file link.")
        return user, None

    def authenticate_header(self, request):
        return KEYWORD
