"""Security middleware: throttle the Django admin login and send a CSP header."""
import logging

from django.conf import settings
from django.http import HttpResponse
from django.urls import NoReverseMatch, reverse

from . import ratelimit

logger = logging.getLogger(__name__)

ADMIN_LOGIN_MAX_ATTEMPTS = 5
ADMIN_LOGIN_IP_MAX_ATTEMPTS = 20
ADMIN_LOGIN_WINDOW = 15 * 60


class AdminLoginThrottleMiddleware:
    """Apply the same lockout rules to /admin/login/ as to the dashboard login.

    A POST that comes back 200 re-rendered the login form, i.e. it failed.
    A 302 means the login succeeded.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            login_path = reverse('admin:login')
        except NoReverseMatch:
            return self.get_response(request)

        if request.method != 'POST' or request.path != login_path:
            return self.get_response(request)

        ip = ratelimit.client_ip(request)
        username = request.POST.get('username', '').strip().lower()[:150]
        pair_key = f'{ip}|{username}'

        if (ratelimit.is_limited('admin-login', pair_key, ADMIN_LOGIN_MAX_ATTEMPTS, ADMIN_LOGIN_WINDOW)
                or ratelimit.is_limited('admin-login-ip', ip, ADMIN_LOGIN_IP_MAX_ATTEMPTS, ADMIN_LOGIN_WINDOW)):
            logger.warning('Admin login throttled for ip=%s', ip)
            return HttpResponse('Too many failed login attempts. Try again in 15 minutes.',
                                status=429, content_type='text/plain')

        response = self.get_response(request)
        if response.status_code == 200:
            ratelimit.record('admin-login', pair_key)
            ratelimit.record('admin-login-ip', ip)
        elif response.status_code in (301, 302):
            ratelimit.clear('admin-login', pair_key)
        return response


class ContentSecurityPolicyMiddleware:
    """Send a Content-Security-Policy header.

    Ships in Report-Only mode by default so a mistake cannot break the site.
    Set CSP_ENFORCE=true once the browser console shows no violations.
    Inline <script> and on*= handlers were removed from all templates, so
    script-src needs no 'unsafe-inline'. Inline style attributes are still used
    widely, so style-src keeps 'unsafe-inline'.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.header = (
            'Content-Security-Policy'
            if getattr(settings, 'CSP_ENFORCE', False)
            else 'Content-Security-Policy-Report-Only'
        )
        cdn = ' https://res.cloudinary.com' if getattr(settings, 'USE_CLOUDINARY', False) else ''
        self.policy = '; '.join([
            "default-src 'self'",
            "script-src 'self'",
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
            "font-src 'self' https://fonts.gstatic.com",
            f"img-src 'self' data: blob:{cdn}",
            "connect-src 'self'",
            "frame-src https://www.google.com",
            "object-src 'none'",
            "base-uri 'self'",
            "form-action 'self'",
            "frame-ancestors 'none'",
        ])

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault(self.header, self.policy)
        return response


class PrivateAreaNoIndexMiddleware:
    """Tell search engines never to index the dashboard or the Django admin."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path
        if path.startswith('/dashboard/') or path.startswith('/' + settings.ADMIN_URL):
            response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        return response
