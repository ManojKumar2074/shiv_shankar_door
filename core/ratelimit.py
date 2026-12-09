"""Small database-backed rate limiter plus trustworthy client-IP detection."""
import logging
import random
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import RateLimitEvent

logger = logging.getLogger(__name__)

PURGE_AFTER = timedelta(days=2)


def client_ip(request):
    """Best-effort real client IP.

    ``X-Forwarded-For`` is client-controlled on its left side: every proxy
    APPENDS the address it saw. So we count from the right and skip only the
    proxies we trust (``TRUSTED_PROXY_COUNT``, default 1 = the hosting load
    balancer). With 0, or when the header is shorter than expected, we fall back
    to ``REMOTE_ADDR``.
    """
    trusted = getattr(settings, 'TRUSTED_PROXY_COUNT', 0)
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
    parts = [p.strip() for p in forwarded.split(',') if p.strip()]
    if trusted > 0 and len(parts) >= trusted:
        return parts[-trusted][:45]
    return (request.META.get('REMOTE_ADDR') or 'unknown')[:45]


def _recent(scope, key, window_seconds):
    since = timezone.now() - timedelta(seconds=window_seconds)
    return RateLimitEvent.objects.filter(scope=scope, key=key, created_at__gte=since)


def is_limited(scope, key, limit, window_seconds):
    """True when ``key`` already has ``limit`` or more events in the window."""
    return _recent(scope, key, window_seconds).count() >= limit


def record(scope, key):
    RateLimitEvent.objects.create(scope=scope, key=key[:200])
    if random.random() < 0.02:       # opportunistic housekeeping
        purge_old()


def consume(scope, key, limit, window_seconds):
    """Allow-and-count in one step. Returns False when over the limit."""
    if is_limited(scope, key, limit, window_seconds):
        return False
    record(scope, key)
    return True


def clear(scope, key):
    RateLimitEvent.objects.filter(scope=scope, key=key).delete()


def purge_old():
    deleted, _ = RateLimitEvent.objects.filter(created_at__lt=timezone.now() - PURGE_AFTER).delete()
    return deleted
