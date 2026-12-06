import io
import os
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from .models import Door, DoorPreview
from .views import process_door_preview

HOUSE_GREEN = (10, 200, 10)


def upload(image, name, fmt='PNG'):
    buf = io.BytesIO()
    image.save(buf, fmt)
    return SimpleUploadedFile(name, buf.getvalue())


def plain(color, size=(200, 300)):
    return Image.new('RGB', size, color)


def brown_panel(mode, margin_color):
    """A 300x600 door: brown panel with a margin around it."""
    image = Image.new(mode, (300, 600), margin_color)
    image.paste((150, 90, 40) if mode == 'RGB' else (150, 90, 40, 255), (40, 40, 260, 560))
    return image


class PreviewFixesTests(TestCase):
    """Transparent door photos and rectangles that touch the photo's edge."""
    RECT = {'x': 20, 'y': 10, 'w': 40, 'h': 80}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.media = tmp.name
        override = override_settings(MEDIA_ROOT=tmp.name)
        override.enable()
        self.addCleanup(override.disable)

    def run_preview(self, door_file, rect):
        door = Door.objects.create(name='Door', image_main=door_file)
        preview = DoorPreview.objects.create(
            door=door, house_image=upload(plain(HOUSE_GREEN, (400, 300)), 'house.png'))
        stored_name = process_door_preview(preview, rect)
        if stored_name is None:
            return None
        with Image.open(os.path.join(self.media, stored_name)) as image:
            return image.convert('RGB')

    # ---- transparency ----
    def test_transparent_png_door_leaves_no_black_frame(self):
        door = upload(brown_panel('RGBA', (0, 0, 0, 0)), 'door.png')
        image = self.run_preview(door, self.RECT)
        near_edge = image.getpixel((int(0.20 * 400) + 10, 150))
        centre = image.getpixel((int(0.40 * 400), 150))
        self.assertGreater(max(near_edge), 60, near_edge)
        self.assertGreater(near_edge[0], near_edge[1], near_edge)
        self.assertGreater(centre[0], centre[1], centre)

    def test_partially_transparent_door_blends_with_the_house(self):
        door = upload(Image.new('RGBA', (300, 600), (200, 50, 50, 128)), 'door.png')
        pixel = self.run_preview(door, self.RECT).getpixel((int(0.40 * 400), 150))
        self.assertGreater(pixel[0], 30, pixel)
        self.assertLess(pixel[1], 180, pixel)

    def test_jpeg_product_image_is_composited_into_the_box_only(self):
        door = upload(brown_panel('RGB', (255, 255, 255)), 'door.jpg', 'JPEG')
        image = self.run_preview(door, self.RECT)
        inside, outside = image.getpixel((int(0.40 * 400), 150)), image.getpixel((5, 5))
        self.assertGreater(inside[0], inside[1], inside)
        self.assertTrue(all(abs(a - b) <= 8 for a, b in zip(outside, HOUSE_GREEN)), outside)

    # ---- rectangles ----
    def test_overshoot_is_trimmed_and_stays_inside_the_photo(self):
        door = upload(plain((150, 90, 40)), 'door.png')
        image = self.run_preview(door, {'x': 90.0, 'y': 90.0, 'w': 10.4, 'h': 10.4})
        self.assertIsNotNone(image)
        self.assertEqual(image.size, (400, 300))
        corner = image.getpixel((399, 299))
        self.assertGreater(corner[0], corner[1], corner)
        outside = image.getpixel((350, 260))
        self.assertTrue(all(abs(a - b) <= 8 for a, b in zip(outside, HOUSE_GREEN)), outside)

    def test_invalid_rectangles_are_rejected(self):
        invalid = {
            'negative x': {'x': -5.0, 'y': 10.0, 'w': 20.0, 'h': 20.0},
            'negative y': {'x': 10.0, 'y': -5.0, 'w': 20.0, 'h': 20.0},
            'zero width': {'x': 10.0, 'y': 10.0, 'w': 0.0, 'h': 20.0},
            'zero height': {'x': 10.0, 'y': 10.0, 'w': 20.0, 'h': 0.0},
            'outside the photo': {'x': 120.0, 'y': 10.0, 'w': 10.0, 'h': 10.0},
            'overshoot beyond tolerance': {'x': 90.0, 'y': 10.0, 'w': 20.0, 'h': 20.0},
            'not a number': {'x': float('nan'), 'y': 10.0, 'w': 20.0, 'h': 20.0},
            'infinite': {'x': 10.0, 'y': 10.0, 'w': float('inf'), 'h': 20.0},
        }
        for label, rect in invalid.items():
            with self.subTest(rect=label):
                self.assertIsNone(self.run_preview(upload(plain((150, 90, 40)), 'door.png'), rect))
