import csv
import io
import tempfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from doors.models import Door, Inquiry

from .forms import MAX_PRODUCT_IMAGE_BYTES
from .templatetags.dashboard_extras import wa_number


def image_file(name='door.png', size=(60, 90)):
    buffer = io.BytesIO()
    Image.new('RGB', size, (120, 80, 40)).save(buffer, 'PNG')
    return SimpleUploadedFile(name, buffer.getvalue(), content_type='image/png')


BASE_FORM = {
    'name': 'Royal Teak', 'material': 'hard_wood', 'description': 'A fine door.',
    'category': ['main_entrance', 'bedroom'], 'height': ['72', '78'],
    'width': ['30'], 'thickness': ['30'], 'finish_type': ['matte'],
    'sft_rate': '270', 'features': 'Termite proof',
}


class StaffTestCase(TestCase):
    def setUp(self):
        User.objects.create_user(username='owner', password='right-pass-123', is_staff=True)
        self.client.login(username='owner', password='right-pass-123')
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        override = override_settings(MEDIA_ROOT=self.tmp.name)
        override.enable()
        self.addCleanup(override.disable)


class ProductFormTests(StaffTestCase):
    def post_add(self, **overrides):
        data = {**BASE_FORM, 'image_main': image_file(), **overrides}
        return self.client.post(reverse('dashboard_product_add'), data)

    def test_add_stores_multi_selects_as_comma_separated_tokens(self):
        response = self.post_add()
        self.assertEqual(response.status_code, 302)
        door = Door.objects.get()
        self.assertEqual(door.category, 'main_entrance,bedroom')
        self.assertEqual(door.height, '72,78')
        self.assertEqual(door.sft_rate, '270')
        self.assertIsNone(door.price_min)
        self.assertTrue(door.image_main.name.startswith('doors/'))

    def test_pooja_door_takes_a_fixed_price_and_drops_the_rate(self):
        response = self.post_add(category=['pooja'], pooja_price='25000')
        self.assertEqual(response.status_code, 302)
        door = Door.objects.get()
        self.assertEqual(door.price_min, 25000)
        self.assertFalse(door.sft_rate)

    def test_missing_category_is_a_validation_error_not_a_crash(self):
        response = self.post_add(category=[])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Door.objects.count(), 0)

    def test_invalid_choice_is_rejected(self):
        response = self.post_add(height=['99'])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Door.objects.count(), 0)

    def test_main_image_is_required_when_adding(self):
        data = {**BASE_FORM}
        response = self.client.post(reverse('dashboard_product_add'), data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Door.objects.count(), 0)

    def test_non_image_upload_is_rejected(self):
        bad = SimpleUploadedFile('x.png', b'not an image', content_type='image/png')
        response = self.client.post(reverse('dashboard_product_add'), {**BASE_FORM, 'image_main': bad})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Door.objects.count(), 0)

    def test_oversized_upload_is_rejected(self):
        with override_settings():
            from unittest.mock import patch
            with patch('dashboard.forms.MAX_PRODUCT_IMAGE_BYTES', 10):
                response = self.post_add()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Door.objects.count(), 0)
        self.assertGreater(MAX_PRODUCT_IMAGE_BYTES, 10)

    def test_too_many_pixels_is_rejected(self):
        from unittest.mock import patch
        with patch('dashboard.forms.MAX_PRODUCT_IMAGE_PIXELS', 100):
            response = self.post_add()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Door.objects.count(), 0)

    def test_edit_prepopulates_and_updates(self):
        self.post_add()
        door = Door.objects.get()
        page = self.client.get(reverse('dashboard_product_edit', args=[door.pk]))
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.context['form'].initial['category'], ['main_entrance', 'bedroom'])

        data = {**BASE_FORM, 'name': 'Renamed', 'category': ['office']}
        response = self.client.post(reverse('dashboard_product_edit', args=[door.pk]), data)
        self.assertEqual(response.status_code, 302)
        door.refresh_from_db()
        self.assertEqual((door.name, door.category), ('Renamed', 'office'))
        self.assertTrue(door.image_main)            # untouched photo is kept

    def test_replacing_a_photo_in_the_form_deletes_the_old_file(self):
        import os
        self.post_add()
        door = Door.objects.get()
        old_path = door.image_main.path
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                reverse('dashboard_product_edit', args=[door.pk]),
                {**BASE_FORM, 'image_main': image_file('new.png')},
            )
        door.refresh_from_db()
        self.assertFalse(os.path.exists(old_path))
        self.assertTrue(os.path.exists(door.image_main.path))

    def test_anonymous_users_are_sent_to_login(self):
        self.client.logout()
        response = self.client.get(reverse('dashboard_product_add'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/dashboard/login/', response['Location'])

    def test_product_list_category_filter_is_exact(self):
        Door.objects.create(name='A', category='office', material='hard_wood', description='d', height='72', width='30',
                            thickness='30', finish_type='matte')
        Door.objects.create(name='B', category='home_office', material='hard_wood', description='d', height='72',
                            width='30', thickness='30', finish_type='matte')
        response = self.client.get(reverse('dashboard_products'), {'category': 'office'})
        names = [p.name for p in response.context['products']]
        self.assertEqual(names, ['A'])


class InquiryDashboardTests(StaffTestCase):
    def setUp(self):
        super().setUp()
        Inquiry.objects.create(name='Asha', phone='+919876543210', message='hello')
        Inquiry.objects.create(name='=HYPERLINK("http://evil")', phone='9876543210', message='+cmd', status='contacted')

    def test_csv_export_has_all_rows_and_neutralises_formulas(self):
        response = self.client.get(reverse('dashboard_inquiry_export'))
        self.assertEqual(response.status_code, 200)
        self.assertIn('text/csv', response['Content-Type'])
        self.assertIn('attachment; filename="inquiries-', response['Content-Disposition'])
        rows = list(csv.reader(io.StringIO(response.content.decode('utf-8-sig'))))
        self.assertEqual(rows[0][:4], ['ID', 'Received', 'Name', 'Phone'])
        self.assertEqual(len(rows), 3)
        text = response.content.decode('utf-8')
        self.assertIn("'=HYPERLINK", text)
        self.assertNotIn(',=HYPERLINK', text)

    def test_csv_export_can_filter_by_status(self):
        response = self.client.get(reverse('dashboard_inquiry_export'), {'status': 'contacted'})
        rows = list(csv.reader(io.StringIO(response.content.decode('utf-8-sig'))))
        self.assertEqual(len(rows), 2)

    def test_csv_export_requires_staff(self):
        self.client.logout()
        response = self.client.get(reverse('dashboard_inquiry_export'))
        self.assertEqual(response.status_code, 302)

    def test_whatsapp_link_uses_a_clean_number(self):
        response = self.client.get(reverse('dashboard_inquiries'))
        html = response.content.decode()
        self.assertIn('https://wa.me/919876543210?text=', html)
        self.assertNotIn('wa.me/9191', html)

    def test_unread_badge_only_on_dashboard_pages(self):
        dash = self.client.get(reverse('dashboard_home'))
        public = self.client.get(reverse('home'))
        self.assertEqual(dash.context['new_inquiry_count'], 1)
        self.assertNotIn('new_inquiry_count', public.context)


class WaNumberFilterTests(SimpleTestCase):
    def test_formats(self):
        for raw, expected in [
            ('+91 98765 43210', '919876543210'),
            ('098765-43210', '919876543210'),
            ('9876543210', '919876543210'),
            ('919876543210', '919876543210'),
            ('', ''),
            (None, ''),
        ]:
            with self.subTest(raw=raw):
                self.assertEqual(wa_number(raw), expected)
