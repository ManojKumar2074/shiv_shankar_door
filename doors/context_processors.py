from urllib.parse import quote

from django.conf import settings

from .models import Door

WHATSAPP_GREETING = "Hello, I'm interested in your door designs."


def site_context(request):
    return {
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
