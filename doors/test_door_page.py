import io
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Door

STATIC = override_settings(
    STATICFILES_STORAGE='django.contrib.staticfiles.storage.StaticFilesStorage',
    WHATSAPP_NUMBER='911234567890',
)


def photo(name='door.png'):
    buf = io.BytesIO()
    Image.new('RGB', (60, 90), (150, 90, 40)).save(buf, 'PNG')
    return SimpleUploadedFile(name, buf.getvalue())


@STATIC
class DoorPageTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        media = override_settings(MEDIA_ROOT=tmp.name)
        media.enable()
        self.addCleanup(media.disable)
        self.door = Door.objects.create(
            name='Fancy & Co "Door"', category='interior', sft_rate='300',
            thickness='30', height='78', width='30', image_main=photo())
        self.url = reverse('door_detail', args=[self.door.pk])

    def test_thickness_shows_the_doors_real_value(self):
        html = self.client.get(self.url).content.decode()
        self.assertIn('>30 mm<', html)
        self.assertNotIn('>32 mm<', html)

    def test_several_thicknesses_are_all_listed(self):
        self.door.thickness = '30,32'
        self.door.save()
        html = self.client.get(self.url).content.decode()
        self.assertIn('>30 mm<', html)
        self.assertIn('>32 mm<', html)

    def test_inquiry_redirects_back_to_the_form(self):
        response = self.client.post(self.url, {'name': 'TEST', 'phone': '9876543210', 'message': 'hi'})
        self.assertRedirects(response, self.url + '#inquiryForm', fetch_redirect_response=False)

    def test_confirmation_is_shown_exactly_once(self):
        response = self.client.post(
            self.url, {'name': 'TEST', 'phone': '9876543210', 'message': 'hi'}, follow=True)
        self.assertContains(response, 'Your inquiry has been received', count=1)

    def test_other_pages_still_show_messages_through_the_base_template(self):
        response = self.client.post(
            reverse('contact'), {'name': 'TEST', 'phone': '9876543210', 'message': 'hi'}, follow=True)
        self.assertContains(response, 'Thank you for reaching out', count=1)

    def test_whatsapp_link_is_url_encoded(self):
        url = self.client.get(self.url).context['whatsapp_url']
        self.assertTrue(url.startswith('https://wa.me/911234567890?text='))
        self.assertIn('Fancy%20%26%20Co%20%22Door%22', url)
        self.assertNotIn('&', url.split('?text=')[1])


@STATIC
class BlankMainImageTests(TestCase):
    """A door without a main photo must not crash the public pages."""

    def setUp(self):
        self.door = Door.objects.create(
            name='No photo', category='interior', sft_rate='300', is_featured=True)

    def test_public_pages_still_load(self):
        for url in (reverse('home'), reverse('gallery'), reverse('door_detail', args=[self.door.pk])):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'logo')

    def test_main_image_url_falls_back_to_the_logo(self):
        self.assertIn('logo', self.door.main_image_url)
        self.assertEqual(self.door.get_all_images(), [])

    def test_main_image_url_uses_the_photo_when_there_is_one(self):
        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            self.door.image_main.save('real.png', photo('real.png'), save=True)
            # Stored names are random (unguessable), so check it is the uploaded photo, not the logo.
            self.assertTrue(self.door.main_image_url.endswith('.png'))
            self.assertIn('/doors/', self.door.main_image_url)
            self.assertNotIn('logo', self.door.main_image_url)
            self.assertEqual(len(self.door.get_all_images()), 1)
