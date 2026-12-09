import os
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser, User
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from core.models import RateLimitEvent
from doors.models import Door

from . import views


class SafeNextUrlTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_external_next_url_falls_back_to_dashboard(self):
        request = self.factory.get(
            reverse('dashboard_login'),
            {'next': 'https://evil.example'},
            HTTP_HOST='localhost',
        )

        self.assertEqual(
            views._safe_next_url(request),
            reverse('dashboard_home'),
        )

    def test_internal_next_url_is_allowed(self):
        request = self.factory.get(
            reverse('dashboard_login'),
            {'next': '/dashboard/products/'},
            HTTP_HOST='localhost',
        )

        self.assertEqual(
            views._safe_next_url(request),
            '/dashboard/products/',
        )


class DashboardLogoutTests(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_get_request_is_rejected(self):
        request = self.factory.get(reverse('dashboard_logout'))
        response = views.dashboard_logout(request)

        self.assertEqual(response.status_code, 405)

    @patch('dashboard.views.logout')
    def test_post_request_logs_out_and_redirects(self, mock_logout):
        request = self.factory.post(reverse('dashboard_logout'))
        request.user = AnonymousUser()
        request.session = {}
        request._messages = SimpleNamespace(
            add=lambda *args, **kwargs: None
        )

        response = views.dashboard_logout(request)

        mock_logout.assert_called_once_with(request)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.url,
            reverse('dashboard_login'),
        )


class LoginThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.render_patcher = patch(
            'dashboard.views.render',
            side_effect=lambda request, template, context=None, status=None:
                HttpResponse(status=status or 200),
        )
        self.render_patcher.start()

        User.objects.create_user(
            username='owner',
            password='right-pass-123',
            is_staff=True,
        )

    def tearDown(self):
        self.render_patcher.stop()
        cache.clear()

    def _post(self, password):
        return self.client.post(
            reverse('dashboard_login'),
            {
                'username': 'owner',
                'password': password,
            },
            HTTP_HOST='localhost',
        )

    def test_locks_after_five_failures(self):
        codes = [
            self._post('wrong').status_code
            for _ in range(7)
        ]

        self.assertEqual(
            codes,
            [200, 200, 200, 200, 200, 429, 429],
        )

    def test_correct_password_blocked_while_locked(self):
        for _ in range(5):
            self._post('wrong')

        response = self._post('right-pass-123')

        self.assertEqual(response.status_code, 429)

    def test_success_clears_counter(self):
        for _ in range(3):
            self._post('wrong')

        response = self._post('right-pass-123')

        self.assertEqual(response.status_code, 302)

        self.assertEqual(
            RateLimitEvent.objects.filter(scope='dash-login').count(),
            0,
        )

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_spoofed_forwarded_for_does_not_bypass_lock(self):
        # The hosting proxy APPENDS the real client address (203.0.113.7);
        # whatever the client puts on the left of the header is ignored.
        for i in range(5):
            self.client.post(
                reverse('dashboard_login'),
                {'username': 'owner', 'password': 'wrong'},
                HTTP_HOST='localhost',
                HTTP_X_FORWARDED_FOR=f'10.0.0.{i}, 203.0.113.7',
            )

        response = self.client.post(
            reverse('dashboard_login'),
            {'username': 'owner', 'password': 'wrong'},
            HTTP_HOST='localhost',
            HTTP_X_FORWARDED_FOR='10.9.9.9, 203.0.113.7',
        )

        self.assertEqual(response.status_code, 429)

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_attacker_cannot_lock_the_owner_out_from_another_ip(self):
        for _ in range(6):
            self.client.post(
                reverse('dashboard_login'),
                {'username': 'owner', 'password': 'wrong'},
                HTTP_HOST='localhost',
                HTTP_X_FORWARDED_FOR='198.51.100.9',
            )

        response = self.client.post(
            reverse('dashboard_login'),
            {'username': 'owner', 'password': 'right-pass-123'},
            HTTP_HOST='localhost',
            HTTP_X_FORWARDED_FOR='203.0.113.7',
        )

        self.assertEqual(response.status_code, 302)

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_one_ip_guessing_many_usernames_is_limited(self):
        codes = [
            self.client.post(
                reverse('dashboard_login'),
                {'username': f'user{i}', 'password': 'wrong'},
                HTTP_HOST='localhost',
                HTTP_X_FORWARDED_FOR='198.51.100.50',
            ).status_code
            for i in range(22)
        ]

        self.assertEqual(codes[:20], [200] * 20)
        self.assertEqual(codes[20:], [429, 429])


class AdminLoginThrottleTests(TestCase):
    """The Django admin login gets the same lockout as the dashboard."""

    def _post(self, password, ip='198.51.100.9'):
        return self.client.post(
            reverse('admin:login'),
            {'username': 'owner', 'password': password, 'next': '/admin/'},
            HTTP_HOST='localhost',
            HTTP_X_FORWARDED_FOR=ip,
        )

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_admin_login_locks_after_five_failures(self):
        User.objects.create_user(username='owner', password='right-pass-123', is_staff=True, is_superuser=True)
        codes = [self._post('wrong').status_code for _ in range(7)]
        self.assertEqual(codes, [200, 200, 200, 200, 200, 429, 429])

    @override_settings(TRUSTED_PROXY_COUNT=1)
    def test_admin_login_still_works_for_the_right_password(self):
        User.objects.create_user(username='owner', password='right-pass-123', is_staff=True, is_superuser=True)
        self.assertEqual(self._post('right-pass-123').status_code, 302)


class DoorImageCleanupTests(TestCase):

    def setUp(self):
        User.objects.create_user(
            username='owner',
            password='pass-12345',
            is_staff=True,
        )

        self.client.login(
            username='owner',
            password='pass-12345',
        )

    def fake_image(self, name):
        return SimpleUploadedFile(
            name,
            b'\x89PNG\r\n\x1a\n' + b'0' * 64,
            content_type='image/png',
        )

    def make_door(self):
        door = Door.objects.create(
            name='Cleanup test',
            category='bedroom',
            material='hard_wood',
            description='Test door',
            height='80',
            width='30',
            thickness='35',
            finish_type='matte',
            image_main=self.fake_image('main.png'),
            image_2=self.fake_image('second.png'),
            image_3=self.fake_image('third.png'),
            image_4=self.fake_image('fourth.png'),
        )

        return door

    def test_delete_removes_all_image_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            with override_settings(MEDIA_ROOT=tmp):

                door = self.make_door()

                image_paths = [
                    door.image_main.path,
                    door.image_2.path,
                    door.image_3.path,
                    door.image_4.path,
                ]

                self.assertTrue(
                    all(os.path.exists(path) for path in image_paths)
                )

                # Files are removed when the delete commits (doors.signals).
                with self.captureOnCommitCallbacks(execute=True):
                    response = self.client.post(
                        reverse('dashboard_product_delete', args=[door.pk])
                    )

                self.assertEqual(response.status_code, 302)

                self.assertFalse(
                    Door.objects.filter(pk=door.pk).exists()
                )

                for path in image_paths:
                    self.assertFalse(os.path.exists(path))

    def test_delete_preserves_ajax_response(self):
        with tempfile.TemporaryDirectory() as tmp:
            with override_settings(MEDIA_ROOT=tmp):

                door = self.make_door()

                response = self.client.post(
                    reverse('dashboard_product_delete', args=[door.pk]),
                    HTTP_X_REQUESTED_WITH='XMLHttpRequest',
                )

                self.assertEqual(response.status_code, 200)

                self.assertEqual(
                    response.json(),
                    {
                        'success': True,
                        'message': '"Cleanup test" deleted.'
                    }
                )

    def test_remove_secondary_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            with override_settings(MEDIA_ROOT=tmp):

                door = self.make_door()

                image_path = door.image_2.path

                response = self.client.post(
                    reverse(
                        'dashboard_remove_image',
                        args=[door.pk, '2']
                    )
                )

                self.assertEqual(response.status_code, 200)

                door.refresh_from_db()

                self.assertFalse(door.image_2)
                self.assertFalse(os.path.exists(image_path))

    def test_main_image_cannot_be_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with override_settings(MEDIA_ROOT=tmp):

                door = self.make_door()

                image_path = door.image_main.path

                response = self.client.post(
                    reverse(
                        'dashboard_remove_image',
                        args=[door.pk, 'main']
                    )
                )

                self.assertEqual(response.status_code, 400)

                self.assertFalse(response.json()['success'])

                door.refresh_from_db()

                self.assertTrue(door.image_main)
                self.assertTrue(os.path.exists(image_path))

    def test_invalid_slot_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with override_settings(MEDIA_ROOT=tmp):
                door = self.make_door()

                response = self.client.post(
                    reverse(
                        'dashboard_remove_image',
                        args=[door.pk, '9']
                    )
                )

                self.assertEqual(response.status_code, 400)

    def test_storage_failure_preserves_image_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            with override_settings(MEDIA_ROOT=tmp):
                door = self.make_door()
                factory = RequestFactory()
                request = factory.post(
                    reverse('dashboard_remove_image', args=[door.pk, '2'])
                )
                request.user = User.objects.get(username='owner')

                with patch.object(
                    door.image_2.storage,
                    'delete',
                    side_effect=OSError('Storage unavailable'),
                ), patch('dashboard.views.logger.exception'):
                    response = views.remove_image(request, door.pk, '2')

                self.assertEqual(response.status_code, 500)

                door.refresh_from_db()

                self.assertTrue(door.image_2)
