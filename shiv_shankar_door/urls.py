from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.sitemaps.views import sitemap
from django.views.generic import RedirectView

from core.views import robots_txt
from doors.sitemaps import DoorSitemap, StaticViewSitemap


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
    path('robots.txt', robots_txt, name='robots_txt'),
    path('sitemap.xml', sitemap, {'sitemaps': {'pages': StaticViewSitemap, 'doors': DoorSitemap}}, name='django.contrib.sitemaps.views.sitemap'),
    path(settings.ADMIN_URL, admin.site.urls),
    path('dashboard/', include('dashboard.urls')),
    path('', include('doors.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATICFILES_DIRS[0])
