from urllib.parse import quote

from django.conf import settings
from django.templatetags.static import static

from .models import Door

WHATSAPP_GREETING = "Hello, I'm interested in your door designs."


def site_context(request):
    site_url = request.build_absolute_uri('/').rstrip('/')
    return {
        'canonical_url': request.build_absolute_uri(request.path),
        'site_url': site_url,
        'default_share_image': request.build_absolute_uri(static('image/logo.png')),
        'organization_schema': {
            '@context': 'https://schema.org',
            '@type': 'Organization',
            'name': 'Shiv Shankar Door',
            'url': site_url + '/',
            'logo': request.build_absolute_uri(static('image/logo.png')),
            'email': settings.BUSINESS_EMAIL,
            'telephone': settings.BUSINESS_PHONE_1,
        },
        'site_name': 'Shiv Shankar Door',
        'footer_categories': Door.CATEGORY_CHOICES,
        'whatsapp_number': settings.WHATSAPP_NUMBER,
        'business_phone_1': settings.BUSINESS_PHONE_1,
        'business_phone_2': settings.BUSINESS_PHONE_2,
        'business_email': settings.BUSINESS_EMAIL,
        'maps_url': settings.MAPS_URL,
        'whatsapp_float_url': (
            f'https://wa.me/{settings.WHATSAPP_NUMBER}?text={quote(WHATSAPP_GREETING)}'
        ),
    }
