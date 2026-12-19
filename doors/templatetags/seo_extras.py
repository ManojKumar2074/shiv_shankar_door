import json

from django import template
from django.utils.safestring import mark_safe

register = template.Library()


@register.simple_tag
def json_ld(data):
    """Render a dict as a JSON-LD <script> block.

    '<', '>' and '&' are escaped to \\uXXXX so customer-supplied text can never
    close the script element or inject markup. (django's json_script only
    produces type="application/json", which search engines ignore.)
    """
    payload = (
        json.dumps(data, ensure_ascii=False)
        .replace('<', '\\u003c')
        .replace('>', '\\u003e')
        .replace('&', '\\u0026')
    )
    return mark_safe(f'<script type="application/ld+json">{payload}</script>')
