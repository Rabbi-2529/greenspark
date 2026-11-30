"""Root URL configuration."""

from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

urlpatterns = [
    # The console is the only way in. django.contrib.admin used to be mounted
    # under this one; it came out in Phase 10, once every model in the project
    # was reachable here.
    path(settings.CONSOLE_URL, include("apps.console.urls")),
    path("", include("apps.website.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler404 = "apps.website.views.page_not_found"
handler500 = "apps.website.views.server_error"
