import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

import dj_database_url
from csp.constants import NONE, SELF
from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE_DIR.parent
FRONTEND_DIST = BASE_DIR / "frontend_dist"

# run.py sets COMPARTMENT_LOCAL so a local run never picks up deploy settings from .env.
if os.environ.get("COMPARTMENT_LOCAL") != "1":
    load_dotenv(REPO_ROOT / ".env")


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is off.")
    # Local demo only: a throwaway key, so sessions reset whenever the server restarts.
    SECRET_KEY = get_random_secret_key()

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost" if DEBUG else "")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
# Render sets this to the service's own *.onrender.com name, so the live site needs no host settings.
RENDER_HOST = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")
if RENDER_HOST:
    ALLOWED_HOSTS.append(RENDER_HOST)
    CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_HOST}")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "csp",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "csp.middleware.CSPMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    {"NAME": "core.validators.NotDemoPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "core.User"

# The built SPA (Vite output, committed) is served by Django from /static/.
STATIC_URL = "/static/"
STATICFILES_DIRS = [FRONTEND_DIST]
# WhiteNoise serves frontend_dist directly, so deploys need no collectstatic step.
WHITENOISE_USE_FINDERS = True
# Vite names built assets app-<hash>.js; those can be cached forever.
WHITENOISE_IMMUTABLE_FILE_TEST = r"^assets/.+-[A-Za-z0-9_-]{8,}\.\w+$"

# Uploaded document files. Never served from a public URL: core.file_views streams each one
# only after the access policy allows it. Production should point this at a persistent disk.
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT", BASE_DIR / "media"))
if sys.argv[1:2] == ["test"]:
    # manage.py test: files go to a throwaway folder. The seed tests run `seed --reset`, which empties
    # MEDIA_ROOT/attachments, and must not delete the files of a local demo running at the same time.
    MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="compartment-test-media-"))
    atexit.register(shutil.rmtree, MEDIA_ROOT, ignore_errors=True)
ATTACHMENT_MAX_BYTES = 10 * 1024 * 1024

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["core.authentication.BearerTokenAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_THROTTLE_RATES": {"auth": "5/min"},
    # How many proxies in front of the app append to X-Forwarded-For. 0 = use the socket address. Without
    # this DRF keys the sign-in limit on the whole header, which the client can change to dodge the limit.
    "NUM_PROXIES": int(os.environ.get("DJANGO_NUM_PROXIES", "0")),
}

# Sign-in is a bearer token (core/authentication.py), not a cookie, because the frontend runs on GitHub Pages,
# another site. A token lasts 8 hours; a signed file link (for <img>/<iframe> previews) lasts 10 minutes.
TOKEN_TTL_SECONDS = 60 * 60 * 8
FILE_LINK_TTL_SECONDS = 60 * 10
# The API itself sets no cookies. These only matter for Django's own session/CSRF machinery, kept strict.
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

# Which other sites' pages may call the API from the browser (CORS). Only the GitHub Pages frontend, set in
# render.yaml. Empty locally: run.py serves the frontend from this same origin, which needs no CORS.
# On Render (RENDER_HOST set) the default is this project's Pages site, so the live split works even if the
# Blueprint's env vars were not synced; the env var overrides it.
PAGES_ORIGIN = "https://benjamin-elmore.github.io"
PAGES_URL = f"{PAGES_ORIGIN}/CSCI3210-FINAL/"
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", PAGES_ORIGIN if RENDER_HOST else "")
CORS_URLS_REGEX = r"^/api/.*$"
CORS_ALLOW_CREDENTIALS = False  # no cookies cross-site; the token travels in the Authorization header
# Where the frontend lives when it isn't served by this app (GitHub Pages). Page visits to the API host
# are sent there. Empty locally.
FRONTEND_URL = os.environ.get("FRONTEND_URL", PAGES_URL if RENDER_HOST else "")

X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"

# Test logins handed out to graders: they can't open Stats or the audit log or change a Security Officer.
TEST_LOGINS = [u.strip() for u in os.environ.get("TEST_LOGINS", "officer,lead_all").split(",") if u.strip()]

# Umami analytics (cookie-free page views). Off unless UMAMI_WEBSITE_ID is set; core.views.spa adds the
# script tag, and the CSP below allows only that script's origin.
UMAMI_WEBSITE_ID = os.environ.get("UMAMI_WEBSITE_ID", "")
UMAMI_SCRIPT_URL = os.environ.get("UMAMI_SCRIPT_URL", "https://cloud.umami.is/script.js")
UMAMI_ORIGIN = "/".join(UMAMI_SCRIPT_URL.split("/")[:3]) if UMAMI_WEBSITE_ID else ""

CONTENT_SECURITY_POLICY = {
    "DIRECTIVES": {
        "default-src": [SELF],
        "script-src": [SELF, *filter(None, [UMAMI_ORIGIN])],
        "style-src": [SELF],
        "img-src": [SELF, "data:"],
        "font-src": [SELF],
        "connect-src": [SELF, *filter(None, [UMAMI_ORIGIN])],
        "object-src": [NONE],
        "base-uri": [SELF],
        "form-action": [SELF],
        "frame-ancestors": [NONE],
    }
}

if not DEBUG:
    SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SSL_REDIRECT", "1") == "1"
    # The host's health check calls over plain HTTP from inside its network.
    SECURE_REDIRECT_EXEMPT = [r"^api/health/$"]
    # The host terminates TLS and forwards plain HTTP with this header.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    # Preload is a one-way submission to browser vendors; wrong for a course project's host name.
    SILENCED_SYSTEM_CHECKS = ["security.W021"]
