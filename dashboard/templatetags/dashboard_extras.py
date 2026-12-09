import re

from django import template

register = template.Library()


@register.filter
def wa_number(phone):
    """Phone -> digits for wa.me/<number>, defaulting 10-digit numbers to +91.

    '+91 98765 43210', '098765-43210' and '9876543210' all become 919876543210.
    (The old template glued '91' in front, producing 9191... for +91 numbers.)
    """
    digits = re.sub(r'\D', '', phone or '')
    if len(digits) == 11 and digits.startswith('0'):
        digits = digits[1:]
    if len(digits) == 10:
        digits = '91' + digits
    return digits
