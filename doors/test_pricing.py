import io
import tempfile
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import Door, Inquiry, MIN_BILLABLE_SQFT


def photo(name='door.png'):
    buf = io.BytesIO()
    Image.new('RGB', (60, 90), (150, 90, 40)).save(buf, 'PNG')
    return SimpleUploadedFile(name, buf.getvalue())


class EstimatePriceTests(TestCase):
    def make(self, **kwargs):
        defaults = dict(name='Teak door', category='interior', sft_rate='300', thickness='30')
        defaults.update(kwargs)
        return Door.objects.create(**defaults)

    def test_normal_size(self):
        estimate = self.make().estimate_price(78, 30)
        self.assertEqual(estimate['raw_sqft'], Decimal('16.25'))
        self.assertEqual(estimate['price'], 4875)
        self.assertFalse(estimate['min_applied'])

    def test_minimum_billable_area_applies(self):
        estimate = self.make().estimate_price(72, 26)
        self.assertEqual(estimate['billable_sqft'], Decimal('16.00'))
        self.assertEqual(estimate['price'], 4800)
        self.assertTrue(estimate['min_applied'])

    def test_minimum_constant_is_16(self):
        self.assertEqual(MIN_BILLABLE_SQFT, 16)

    def test_other_rates(self):
        self.assertEqual(self.make(sft_rate='270').estimate_price(84, 36)['price'], 5670)
        self.assertEqual(self.make(sft_rate='325').estimate_price(84, 36)['price'], 6825)

    def test_no_estimate_for_pooja_custom_or_missing_rate(self):
        self.assertIsNone(self.make(category='pooja').estimate_price(78, 30))
        self.assertIsNone(self.make(sft_rate='custom').estimate_price(78, 30))
        self.assertIsNone(self.make(sft_rate='').estimate_price(78, 30))

    def test_out_of_range_size_raises(self):
        door = self.make()
        for height, width in ((5, 30), (78, 500), (11.9, 30)):
            with self.subTest(size=(height, width)), self.assertRaises(ValueError):
                door.estimate_price(height, width)


@override_settings(STATICFILES_STORAGE='django.contrib.staticfiles.storage.StaticFilesStorage')
class InquiryPricingTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        media = override_settings(MEDIA_ROOT=tmp.name)
        media.enable()
        self.addCleanup(media.disable)
        self.door = Door.objects.create(
            name='Teak door', category='interior', sft_rate='300',
            thickness='30', height='78', width='30', image_main=photo())
        self.url = reverse('door_detail', args=[self.door.pk])

    def post(self, **extra):
        data = {'name': 'TEST', 'phone': '9999999999', 'message': 'Need a quote'}
        data.update(extra)
        return self.client.post(self.url, data)

    def test_server_prices_the_requested_size_into_the_message(self):
        self.post(size_height='78.00', size_width='30.00')
        message = Inquiry.objects.get().message
        self.assertIn('Need a quote', message)
        self.assertIn('Requested size: 78.00 x 30.00 in', message)
        self.assertIn('4,875', message)

    def test_minimum_area_is_applied_on_the_server(self):
        self.post(size_height='72.00', size_width='26.00')
        self.assertIn('4,800', Inquiry.objects.get().message)

    def test_browser_supplied_price_is_ignored(self):
        self.post(size_height='78.00', size_width='30.00', price='1', estimate='1')
        message = Inquiry.objects.get().message
        self.assertIn('4,875', message)
        self.assertNotIn('\u20b91 ', message)

    def test_spoofed_tiny_size_is_rejected(self):
        response = self.post(size_height='1', size_width='30')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Inquiry.objects.count(), 0)

    def test_spoofed_huge_size_is_rejected(self):
        response = self.post(size_height='5000', size_width='30')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Inquiry.objects.count(), 0)

    def test_inquiry_without_a_size_is_unchanged(self):
        self.post()
        self.assertEqual(Inquiry.objects.get().message, 'Need a quote')

    def test_pooja_door_never_gets_an_estimate(self):
        pooja = Door.objects.create(name='Pooja', category='pooja', sft_rate='300',
                                    price_min=25000, image_main=photo('pooja.png'))
        self.client.post(reverse('door_detail', args=[pooja.pk]), {
            'name': 'TEST', 'phone': '9876543210', 'message': 'hi',
            'size_height': '78', 'size_width': '30'})
        self.assertEqual(Inquiry.objects.get().message, 'hi')

    def test_page_has_hidden_size_fields_and_the_minimum_area(self):
        html = self.client.get(self.url).content.decode()
        self.assertIn('id="id_size_height"', html)
        self.assertIn('id="id_size_width"', html)
        self.assertIn('"minSqft": 16', html)
        self.assertNotIn('< 16 ?', html)
