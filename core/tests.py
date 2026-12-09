from datetime import timedelta

from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone

from . import ratelimit
from .models import RateLimitEvent


class ClientIpTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_uses_address_appended_by_the_trusted_proxy(self):
        request = self.factory.get('/', HTTP_X_FORWARDED_FOR='6.6.6.6, 203.0.113.7')
        self.assertEqual(ratelimit.client_ip(request), '203.0.113.7')

    @override_settings(TRUSTED_PROXY_COUNT=2)
    def test_two_trusted_proxies_skip_two_entries_from_the_right(self):
        request = self.factory.get('/', HTTP_X_FORWARDED_FOR='6.6.6.6, 203.0.113.7, 10.0.0.1')
        self.assertEqual(ratelimit.client_ip(request), '203.0.113.7')

    @override_settings(TRUSTED_PROXY_COUNT=0)
    def test_zero_trusted_proxies_ignores_the_header(self):
        request = self.factory.get('/', HTTP_X_FORWARDED_FOR='6.6.6.6', REMOTE_ADDR='192.0.2.1')
        self.assertEqual(ratelimit.client_ip(request), '192.0.2.1')

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_missing_header_falls_back_to_remote_addr(self):
        request = self.factory.get('/', REMOTE_ADDR='192.0.2.1')
        self.assertEqual(ratelimit.client_ip(request), '192.0.2.1')


class RateLimitTests(TestCase):
    def test_consume_allows_up_to_the_limit_then_blocks(self):
        results = [ratelimit.consume('t', 'k', 3, 60) for _ in range(5)]
        self.assertEqual(results, [True, True, True, False, False])

    def test_keys_are_independent(self):
        for _ in range(3):
            ratelimit.consume('t', 'a', 3, 60)
        self.assertTrue(ratelimit.consume('t', 'b', 3, 60))

    def test_old_events_fall_out_of_the_window(self):
        ratelimit.record('t', 'k')
        RateLimitEvent.objects.update(created_at=timezone.now() - timedelta(seconds=120))
        self.assertFalse(ratelimit.is_limited('t', 'k', 1, 60))

    def test_clear_resets_a_key(self):
        for _ in range(3):
            ratelimit.record('t', 'k')
        ratelimit.clear('t', 'k')
        self.assertFalse(ratelimit.is_limited('t', 'k', 1, 60))

    def test_purge_removes_only_old_rows(self):
        ratelimit.record('t', 'old')
        RateLimitEvent.objects.update(created_at=timezone.now() - timedelta(days=3))
        ratelimit.record('t', 'new')
        self.assertEqual(ratelimit.purge_old(), 1)
        self.assertEqual(RateLimitEvent.objects.count(), 1)
