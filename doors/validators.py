import re

from django.core.exceptions import ValidationError

_SEPARATORS = re.compile(r'[\s\-().]')


def normalize_phone(value):
    """Return the phone number as digits with an optional leading '+'.

    Accepts the usual ways people type Indian numbers (+91 98765 43210,
    098765-43210, 9876543210) and any other international number of 10-13
    digits. Raises ValidationError for anything else, so the dashboard and the
    WhatsApp reply link never receive junk.
    """
    cleaned = _SEPARATORS.sub('', (value or '').strip())
    if not re.fullmatch(r'\+?\d{10,13}', cleaned):
        raise ValidationError('Enter a valid phone number, e.g. +91 98765 43210.')
    return cleaned
