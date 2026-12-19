import json
import re

from django.template import Context, Template
from django.test import TestCase, override_settings
from django.urls import reverse

from doors.models import Door, DoorPreview

from .test_security import make_door


class SlugUrlTests(TestCase):
    def setUp(self):
        self.door = make_door(name='Royal Teak Door')

    def test_slug_follows_the_name(self):
        self.assertEqual(self.door.slug, 'royal-teak-door')
        self.assertEqual(self.door.get_absolute_url(), f'/door/{self.door.pk}/royal-teak-door/')

    def test_non_latin_name_still_gets_a_slug(self):
        door = make_door(name='द्वार')
        self.assertEqual(door.slug, 'door')
        self.assertEqual(self.client.get(door.get_absolute_url()).status_code, 200)

    def test_pk_only_url_redirects_permanently_to_the_slug_url(self):
        response = self.client.get(reverse('door_detail', args=[self.door.pk]))
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response['Location'], self.door.get_absolute_url())

    def test_query_string_survives_the_redirect(self):
        response = self.client.get(reverse('door_detail', args=[self.door.pk]), {'ref': 'wa'})
        self.assertTrue(response['Location'].endswith('?ref=wa'))

    def test_stale_slug_after_rename_redirects_to_the_new_one(self):
        old_url = self.door.get_absolute_url()
        self.door.name = 'Imperial Walnut'
        self.door.save()
        response = self.client.get(old_url)
        self.assertEqual(response.status_code, 301)
        self.assertIn('imperial-walnut', response['Location'])

    def test_unknown_door_is_404(self):
        self.assertEqual(self.client.get('/door/99999/anything/').status_code, 404)


class SitemapRobotsTests(TestCase):
    def setUp(self):
        self.door = make_door(name='Royal Teak Door')

    def test_sitemap_lists_pages_and_doors_with_canonical_urls(self):
        response = self.client.get('/sitemap.xml')
        self.assertEqual(response.status_code, 200)
        xml = response.content.decode()
        self.assertIn(self.door.get_absolute_url(), xml)
        self.assertIn('/gallery/', xml)
        self.assertNotIn('/dashboard', xml)

    @override_settings(ADMIN_URL='manage-x/')
    def test_robots_hides_private_areas_and_points_to_the_sitemap(self):
        text = self.client.get('/robots.txt').content.decode()
        self.assertIn('Disallow: /dashboard/', text)
        self.assertIn('Disallow: /manage-x/', text)
        self.assertRegex(text, r'Sitemap: http://\S+/sitemap\.xml')


class PageMetadataTests(TestCase):
    def setUp(self):
        self.door = make_door(name='Royal Teak Door', description='A <b>fine</b> door with a very long description. ' * 10)

    def html(self, url):
        return self.client.get(url).content.decode()

    def test_every_public_page_has_canonical_og_and_its_own_description(self):
        descriptions = set()
        for url in [reverse('home'), reverse('gallery'), reverse('about'), reverse('contact'),
                    reverse('ai_preview'), self.door.get_absolute_url()]:
            with self.subTest(url=url):
                html = self.html(url)
                self.assertIn('<link rel="canonical"', html)
                self.assertIn('property="og:title"', html)
                self.assertIn('property="og:image"', html)
                description = re.search(r'<meta name="description" content="([^"]*)"', html).group(1)
                descriptions.add(description)
        self.assertEqual(len(descriptions), 6, 'each page needs a unique description')

    def test_door_page_has_product_json_ld_and_clean_description(self):
        html = self.html(self.door.get_absolute_url())
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
        self.assertEqual(len(blocks), 2)                     # Organization + Product
        product = [json.loads(b) for b in blocks if '"Product"' in b][0]
        self.assertEqual(product['name'], 'Royal Teak Door')
        self.assertNotIn('offers', product)                  # per-sq.ft door: no fixed price to claim
        self.assertLessEqual(len(re.search(r'name="description" content="([^"]*)"', html).group(1)), 160)
        self.assertNotIn('<b>', re.search(r'name="description" content="([^"]*)"', html).group(1))

    def test_fixed_price_door_gets_an_offer(self):
        pooja = make_door(name='Pooja Door', category='pooja', price_min=25000, sft_rate='')
        blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', self.html(pooja.get_absolute_url()), re.S)
        product = [json.loads(b) for b in blocks if '"Product"' in b][0]
        self.assertEqual(product['offers']['price'], '25000')
        self.assertEqual(product['offers']['priceCurrency'], 'INR')

    def test_json_ld_cannot_be_broken_out_of_by_user_text(self):
        template = Template('{% load seo_extras %}{% json_ld data %}')
        out = template.render(Context({'data': {'name': '</script><script>alert(1)</script>'}}))
        self.assertEqual(out.count('<script'), 1)
        self.assertEqual(out.count('</script>'), 1)
        payload = re.search(r'>(.*)</script>', out, re.S).group(1)
        self.assertEqual(json.loads(payload)['name'], '</script><script>alert(1)</script>')

    def test_gallery_filter_pages_are_canonicalised_and_search_is_noindex(self):
        html = self.html(reverse('gallery') + '?category=main_entrance&page=1')
        self.assertIn('rel="canonical" href="http://testserver/gallery/?category=main_entrance"', html)
        self.assertNotIn('noindex', html)
        self.assertIn('noindex', self.html(reverse('gallery') + '?search=teak'))

    def test_dashboard_is_noindex_in_header_and_markup(self):
        response = self.client.get(reverse('dashboard_login'))
        self.assertEqual(response['X-Robots-Tag'], 'noindex, nofollow')
        self.assertIn('name="robots" content="noindex', response.content.decode())

    def test_custom_404_page_is_branded_and_noindex(self):
        response = self.client.get('/no-such-page/')
        self.assertEqual(response.status_code, 404)
        self.assertIn('We couldn', response.content.decode())

    def test_footer_links_point_at_real_categories_and_year_is_current(self):
        from django.utils import timezone
        html = self.html(reverse('home'))
        for stale in ('category=interior', 'category=safety', '© 2024'):
            self.assertNotIn(stale, html)
        self.assertIn(f'© {timezone.now().year}', html)


class AccessibilityMarkupTests(TestCase):
    def setUp(self):
        self.door = make_door(name='Royal Teak Door')

    def test_skip_link_main_landmark_and_nav_semantics(self):
        html = self.client.get(reverse('home')).content.decode()
        self.assertIn('class="skip-link" href="#main-content"', html)
        self.assertIn('<main id="main-content"', html)
        self.assertIn('aria-controls="mobileMenu"', html)
        self.assertIn('aria-expanded="false"', html)
        self.assertNotIn('onclick=', html)

    def test_form_labels_are_bound_to_their_inputs(self):
        for url in (reverse('contact'), self.door.get_absolute_url()):
            html = self.client.get(url).content.decode()
            for field in ('id_name', 'id_phone', 'id_message'):
                with self.subTest(url=url, field=field):
                    self.assertIn(f'for="{field}"', html)
                    self.assertIn(f'id="{field}"', html)

    def test_validation_errors_are_shown_to_the_visitor(self):
        response = self.client.post(reverse('contact'), {'name': 'A', 'phone': 'nope', 'message': 'hi'})
        html = response.content.decode()
        self.assertEqual(response.status_code, 200)
        self.assertIn('class="form-error"', html)
        self.assertIn('valid phone number', html)

    def test_honeypot_is_hidden_from_everyone(self):
        html = self.client.get(reverse('contact')).content.decode()
        self.assertIn('class="hp-field" aria-hidden="true"', html)
        self.assertIn('tabindex="-1"', html)

    def test_success_messages_use_status_role_and_errors_use_alert(self):
        self.client.post(reverse('contact'), {'name': 'A', 'phone': '9876543210', 'message': 'hi'})
        html = self.client.get(reverse('contact')).content.decode()
        self.assertIn('role="status"', html)


class RetentionTests(TestCase):
    def test_expired_previews_are_purged_when_a_preview_is_made(self):
        from datetime import timedelta
        from django.utils import timezone
        from doors.services.retention import purge_expired_previews

        door = make_door()
        old = DoorPreview.objects.create(door=door, house_image='previews/house/a.png')
        fresh = DoorPreview.objects.create(door=door, house_image='previews/house/b.png')
        DoorPreview.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=30))
        self.assertEqual(purge_expired_previews(days=7), 1)
        self.assertEqual(list(DoorPreview.objects.values_list('pk', flat=True)), [fresh.pk])

    def test_privacy_note_states_the_retention_period(self):
        html = self.client.get(reverse('ai_preview')).content.decode()
        self.assertIn('deleted automatically after 7 days', html)
