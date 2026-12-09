import io
import tempfile
from unittest.mock import patch

from django.core import mail
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from core.models import RateLimitEvent
from doors.models import Door, DoorPreview, Inquiry
from doors.validators import normalize_phone
from django.core.exceptions import ValidationError


def png_bytes(size=(40, 60), color=(200, 30, 30)):
    buffer = io.BytesIO()
    Image.new('RGB', size, color).save(buffer, 'PNG')
    return buffer.getvalue()


def make_door(**kwargs):
    defaults = dict(
        name='Test Door', category='main_entrance', material='steel',
        description='d', height='72', width='30', thickness='30',
        finish_type='matte', sft_rate='270',
    )
    defaults.update(kwargs)
    return Door.objects.create(**defaults)


class PhoneValidatorTests(TestCase):
    def test_accepts_common_indian_formats(self):
        for raw, expected in [
            ('+91 98765 43210', '+919876543210'),
            ('098765-43210', '09876543210'),
            ('9876543210', '9876543210'),
            ('(98765) 43210', '9876543210'),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_phone(raw), expected)

    def test_rejects_junk(self):
        for raw in ['1', 'abc', '98765', '9876543210123456', 'call me', '<script>', '']:
            with self.subTest(raw=raw):
                with self.assertRaises(ValidationError):
                    normalize_phone(raw)


@override_settings(TRUSTED_PROXY_COUNT=0)
class InquiryProtectionTests(TestCase):
    def setUp(self):
        self.door = make_door()
        self.url = reverse('door_detail', args=[self.door.pk])
        self.data = {'name': 'Asha', 'phone': '9876543210', 'message': 'Need a quote'}

    def test_invalid_phone_is_rejected(self):
        response = self.client.post(self.url, {**self.data, 'phone': 'nope'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Inquiry.objects.count(), 0)

    def test_honeypot_drops_bots_but_looks_successful(self):
        response = self.client.post(self.url, {**self.data, 'website': 'http://spam.example'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Inquiry.objects.count(), 0)

    def test_sixth_inquiry_in_an_hour_is_blocked(self):
        codes = [self.client.post(self.url, self.data).status_code for _ in range(6)]
        self.assertEqual(codes, [302] * 5 + [429])
        self.assertEqual(Inquiry.objects.count(), 5)

    def test_contact_form_shares_the_same_limit(self):
        data = {'name': 'Asha', 'phone': '9876543210', 'message': 'Hello'}
        codes = [self.client.post(reverse('contact'), data).status_code for _ in range(6)]
        self.assertEqual(codes, [302] * 5 + [429])

    def test_overlong_message_is_rejected(self):
        response = self.client.post(self.url, {**self.data, 'message': 'x' * 3001})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Inquiry.objects.count(), 0)

    @override_settings(EMAIL_HOST='smtp.example.com', INQUIRY_NOTIFY_EMAIL='owner@example.com')
    def test_owner_is_emailed_when_email_is_configured(self):
        self.client.post(self.url, self.data)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('Asha', mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, ['owner@example.com'])

    @override_settings(EMAIL_HOST='smtp.example.com', INQUIRY_NOTIFY_EMAIL='owner@example.com')
    def test_mail_failure_never_loses_the_inquiry(self):
        with patch('doors.views.send_mail', side_effect=OSError('smtp down')):
            response = self.client.post(self.url, self.data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Inquiry.objects.count(), 1)

    def test_no_email_is_sent_without_email_settings(self):
        self.client.post(self.url, self.data)
        self.assertEqual(len(mail.outbox), 0)


@override_settings(TRUSTED_PROXY_COUNT=0)
class PreviewLimitTests(TestCase):
    def setUp(self):
        self.door = make_door()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.override = override_settings(MEDIA_ROOT=self.tmp.name)
        self.override.enable()
        self.addCleanup(self.override.disable)

    def _post(self):
        return self.client.post(reverse('ai_preview'), {
            'door_id': self.door.pk,
            'rect_x': 10, 'rect_y': 10, 'rect_w': 30, 'rect_h': 60,
            'house_image': SimpleUploadedFile('h.png', png_bytes((200, 300)), content_type='image/png'),
        })

    def test_per_ip_limit_returns_429_and_does_not_process(self):
        with override_settings(RATE_LIMITS={'inquiry': (5, 3600), 'preview': (2, 3600), 'preview-global': (100, 3600)}):
            with patch('doors.views.process_door_preview', return_value=None) as process:
                codes = [self._post().status_code for _ in range(3)]
        self.assertEqual(codes[2], 429)
        self.assertEqual(process.call_count, 2)

    def test_site_wide_limit_protects_the_cpu(self):
        with override_settings(RATE_LIMITS={'inquiry': (5, 3600), 'preview': (100, 3600), 'preview-global': (1, 3600)}):
            with patch('doors.views.process_door_preview', return_value=None):
                codes = [self._post().status_code for _ in range(2)]
        self.assertEqual(codes[1], 429)

    def test_busy_slot_returns_503_without_storing_the_upload(self):
        import doors.views as views
        views._PREVIEW_SLOT.acquire()
        try:
            with override_settings(PREVIEW_BUSY_WAIT_SECONDS=0.05):
                response = self._post()
        finally:
            views._PREVIEW_SLOT.release()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(DoorPreview.objects.count(), 0)

    def test_oversized_resolution_is_rejected(self):
        with patch('doors.forms.PreviewRequestForm.MAX_PIXELS', 1000):
            response = self._post()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(DoorPreview.objects.count(), 0)


class StorageCleanupTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        override = override_settings(MEDIA_ROOT=self.tmp.name)
        override.enable()
        self.addCleanup(override.disable)

    def test_upload_names_are_random_not_the_original_filename(self):
        door = make_door()
        door.image_main.save('IMG_1234.JPG', ContentFile(png_bytes()), save=True)
        self.assertNotIn('IMG_1234', door.image_main.name)
        self.assertTrue(door.image_main.name.endswith('.jpg'))

    def test_replacing_a_photo_deletes_the_old_file(self):
        door = make_door()
        door.image_main.save('a.png', ContentFile(png_bytes()), save=True)
        old_path = door.image_main.path
        with self.captureOnCommitCallbacks(execute=True):
            door.image_main.save('b.png', ContentFile(png_bytes()), save=True)
        import os
        self.assertFalse(os.path.exists(old_path))
        self.assertTrue(os.path.exists(door.image_main.path))

    def test_deleting_a_door_removes_customer_preview_files_too(self):
        import os
        door = make_door()
        door.image_main.save('a.png', ContentFile(png_bytes()), save=True)
        preview = DoorPreview(door=door)
        preview.house_image.save('house.png', ContentFile(png_bytes()), save=False)
        preview.preview_image.save('out.png', ContentFile(png_bytes()), save=False)
        preview.save()
        paths = [door.image_main.path, preview.house_image.path, preview.preview_image.path]
        self.assertTrue(all(os.path.exists(p) for p in paths))

        with self.captureOnCommitCallbacks(execute=True):
            door.delete()

        self.assertFalse(any(os.path.exists(p) for p in paths))
        self.assertEqual(DoorPreview.objects.count(), 0)


class ExactTokenFilterTests(TestCase):
    def setUp(self):
        make_door(name='A', category='office', finish_type='matte,gloss')
        make_door(name='B', category='home_office,bedroom', finish_type='gloss')
        make_door(name='C', category='bedroom, office', finish_type='matte')

    def names(self, qs):
        return sorted(d.name for d in qs)

    def test_category_matches_whole_tokens_only(self):
        self.assertEqual(self.names(Door.objects.in_category('office')), ['A', 'C'])
        self.assertEqual(self.names(Door.objects.in_category('home_office')), ['B'])

    def test_finish_matches_whole_tokens(self):
        self.assertEqual(self.names(Door.objects.with_finish('gloss')), ['A', 'B'])

    def test_garbage_token_returns_nothing(self):
        self.assertEqual(Door.objects.in_category("x') OR 1=1 --").count(), 0)
        self.assertEqual(Door.objects.in_category('').count(), 0)

    def test_gallery_uses_the_exact_filter(self):
        response = self.client.get(reverse('gallery'), {'category': 'office'})
        self.assertEqual(response.context['total_results'], 2)

    def test_gallery_price_filter_keeps_rate_priced_doors(self):
        make_door(name='Pooja cheap', category='pooja', price_min=5000, sft_rate='')
        make_door(name='Pooja dear', category='pooja', price_min=90000, sft_rate='')
        response = self.client.get(reverse('gallery'), {'price_max': '10000'})
        names = {d.name for d in response.context['doors']}
        self.assertIn('Pooja cheap', names)
        self.assertNotIn('Pooja dear', names)
        self.assertIn('A', names)            # per-sq.ft doors are never hidden by a fixed-price cap

    def test_home_category_grid_uses_one_query(self):
        with self.assertNumQueries(4):       # featured, latest, categories, total
            self.client.get(reverse('home'))
