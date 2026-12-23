"""Root URL configuration for Expense Tracker."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    """Lightweight health check endpoint."""
    return Response({"status": "ok", "service": "expense-tracker-api"})


urlpatterns = [
    path("", health_check, name="root-health-check"),
    path("admin/", admin.site.urls),
    path("api/health/", health_check, name="health-check"),
    path("api/auth/", include("accounts.urls")),
    path("api/", include("finance.urls")),
    # Root-level aliases so clients without /api prefix also work
    path("health/", health_check, name="root-health-alias"),
    path("auth/", include(("accounts.urls", "accounts"), namespace="root-accounts")),
    path("", include(("finance.urls", "finance"), namespace="root-finance")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
