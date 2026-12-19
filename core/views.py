from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse
from django.views.decorators.http import require_GET


@require_GET
def robots_txt(request):
    """Keep private areas out of search results and point crawlers to the sitemap."""
    lines = [
        'User-agent: *',
        'Disallow: /dashboard/',
        f'Disallow: /{settings.ADMIN_URL}',
        'Allow: /',
        '',
        f"Sitemap: {request.build_absolute_uri(reverse('django.contrib.sitemaps.views.sitemap'))}",
        '',
    ]
    return HttpResponse('\n'.join(lines), content_type='text/plain; charset=utf-8')
