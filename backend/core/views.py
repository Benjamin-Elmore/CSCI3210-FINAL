from django.conf import settings
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.utils.html import format_html
from django.views.decorators.cache import never_cache
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def health(request):
    return Response({"status": "ok"})


def api_not_found(request):
    return JsonResponse({"detail": "Not found."}, status=404)


@never_cache
def spa(request):
    if settings.FRONTEND_URL:
        # Live site: the frontend is on GitHub Pages, so a page visit to the API host goes there instead.
        # The Pages build routes after the '#', so /documents/42 becomes <FRONTEND_URL>#/documents/42.
        target = settings.FRONTEND_URL.rstrip("/") + "/"
        route = request.get_full_path().lstrip("/")
        return HttpResponseRedirect(target + ("#/" + route if route else ""))
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        return HttpResponse(
            "Frontend build missing. Run: npm run build", status=503, content_type="text/plain"
        )
    html = index.read_text(encoding="utf-8")
    if settings.UMAMI_WEBSITE_ID:
        tag = format_html(
            '<script defer src="{}" data-website-id="{}"></script>',
            settings.UMAMI_SCRIPT_URL,
            settings.UMAMI_WEBSITE_ID,
        )
        html = html.replace("</head>", f"{tag}</head>", 1)
    return HttpResponse(html)
