from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import RedirectView


class FaviconRedirectView(RedirectView):
    """Redirect /favicon.ico to the site icon under STATIC_URL.

    The target is built per request (not at import time) and the trailing slash
    of STATIC_URL is normalised, so '/static', '/static/' and a CDN URL all work.
    """
    permanent = True

    def get_redirect_url(self, *args, **kwargs):
        return settings.STATIC_URL.rstrip('/') + '/image/favicon.png'

urlpatterns = [
    # Browsers ask for /favicon.ico by default; send them to the real icon
    path('favicon.ico', FaviconRedirectView.as_view()),
    path(settings.ADMIN_URL, admin.site.urls),
    path('dashboard/', include('dashboard.urls')),
    path('', include('doors.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATICFILES_DIRS[0])
