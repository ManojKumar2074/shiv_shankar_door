import io
import os
import tempfile
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from .models import Door, DoorPreview


def image_file(name, mode='RGB', size=(200, 300), color=(200, 190, 180), fmt='PNG'):
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, fmt)
    return SimpleUploadedFile(name, buf.getvalue())


class FaviconTests(TestCase):
    def test_favicon_ico_redirects_to_the_real_icon(self):
        response = self.client.get('/favicon.ico')
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response['Location'], '/static/image/favicon.png')

    def test_redirect_is_correct_whatever_the_static_url_looks_like(self):
        cases = {
            '/static/': '/static/image/favicon.png',
            '/static': '/static/image/favicon.png',
            '/assets/v2/': '/assets/v2/image/favicon.png',
            'https://cdn.example.com/static/': 'https://cdn.example.com/static/image/favicon.png',
            'https://cdn.example.com/static': 'https://cdn.example.com/static/image/favicon.png',
        }
        for static_url, expected in cases.items():
            with self.subTest(static_url=static_url), override_settings(STATIC_URL=static_url):
                self.assertEqual(self.client.get('/favicon.ico')['Location'], expected)


class CleanupPreviewsTests(TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        override = override_settings(MEDIA_ROOT=self._tmp.name)
        override.enable()
        self.addCleanup(override.disable)
        self.door = Door.objects.create(name='Door', image_main=image_file('d.png'))

    def make_preview(self, age_days):
        preview = DoorPreview.objects.create(
            door=self.door, house_image=image_file('house.png'),
            preview_image=image_file('result.png'))
        DoorPreview.objects.filter(pk=preview.pk).update(
            created_at=timezone.now() - timedelta(days=age_days))
        return DoorPreview.objects.get(pk=preview.pk)

    def run_command(self, *args):
        out = StringIO()
        call_command('cleanup_previews', *args, stdout=out)
        return out.getvalue()

    def test_deletes_only_old_previews_and_their_files(self):
        old, recent = self.make_preview(10), self.make_preview(1)
        old_files = [old.house_image.path, old.preview_image.path]
        recent_files = [recent.house_image.path, recent.preview_image.path]

        output = self.run_command()

        self.assertIn('Deleted 1 preview', output)
        self.assertEqual(list(DoorPreview.objects.values_list('pk', flat=True)), [recent.pk])
        self.assertFalse(any(os.path.exists(p) for p in old_files))
        self.assertTrue(all(os.path.exists(p) for p in recent_files))

    def test_dry_run_changes_nothing(self):
        old = self.make_preview(10)
        path = old.house_image.path
        output = self.run_command('--dry-run')
        self.assertIn('1 preview(s)', output)
        self.assertEqual(DoorPreview.objects.count(), 1)
        self.assertTrue(os.path.exists(path))

    def test_days_option_is_respected_and_validated(self):
        self.make_preview(10)
        self.run_command('--days', '30')
        self.assertEqual(DoorPreview.objects.count(), 1)
        with self.assertRaises(CommandError):
            self.run_command('--days', '0')

    def test_missing_file_does_not_stop_cleanup(self):
        old = self.make_preview(10)
        os.remove(old.house_image.path)
        self.run_command()
        self.assertEqual(DoorPreview.objects.count(), 0)


class CleanupPreviewsFailureTests(TestCase):
    """If a file cannot be deleted, keep the record so a later run can retry."""

    LOGGER = 'doors.management.commands.cleanup_previews'

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        override = override_settings(MEDIA_ROOT=self._tmp.name)
        override.enable()
        self.addCleanup(override.disable)
        self.door = Door.objects.create(name='Door', image_main=image_file('d.png'))

    def make_old_preview(self, age_days=10):
        preview = DoorPreview.objects.create(
            door=self.door, house_image=image_file('house.png'),
            preview_image=image_file('result.png'))
        DoorPreview.objects.filter(pk=preview.pk).update(
            created_at=timezone.now() - timedelta(days=age_days))
        return DoorPreview.objects.get(pk=preview.pk)

    def run_cleanup(self, *args):
        out = StringIO()
        call_command('cleanup_previews', *args, stdout=out)
        return out.getvalue()

    def failing_delete(self, failing_names):
        """FileSystemStorage.delete that raises for the given stored file names."""
        real_delete = FileSystemStorage.delete

        def delete(storage, name):
            if name in failing_names:
                raise OSError(f'simulated storage failure for {name}')
            return real_delete(storage, name)
        return patch.object(FileSystemStorage, 'delete', delete)

    def test_failed_house_image_deletion_keeps_the_record(self):
        preview = self.make_old_preview()
        house_path, result_path = preview.house_image.path, preview.preview_image.path
        with self.failing_delete({preview.house_image.name}):
            with self.assertLogs(self.LOGGER, level='WARNING'):
                output = self.run_cleanup()
        self.assertTrue(DoorPreview.objects.filter(pk=preview.pk).exists())
        self.assertTrue(os.path.exists(house_path))
        self.assertFalse(os.path.exists(result_path))
        self.assertIn('Deleted 0 preview', output)
        self.assertIn('Kept 1 preview', output)

    def test_failed_preview_image_deletion_keeps_the_record(self):
        preview = self.make_old_preview()
        house_path, result_path = preview.house_image.path, preview.preview_image.path
        with self.failing_delete({preview.preview_image.name}):
            with self.assertLogs(self.LOGGER, level='WARNING'):
                self.run_cleanup()
        self.assertTrue(DoorPreview.objects.filter(pk=preview.pk).exists())
        self.assertFalse(os.path.exists(house_path))
        self.assertTrue(os.path.exists(result_path))

    def test_both_files_failing_keeps_the_record(self):
        preview = self.make_old_preview()
        names = {preview.house_image.name, preview.preview_image.name}
        with self.failing_delete(names):
            with self.assertLogs(self.LOGGER, level='WARNING') as logs:
                self.run_cleanup()
        self.assertTrue(DoorPreview.objects.filter(pk=preview.pk).exists())
        self.assertEqual(len([line for line in logs.output if 'Could not delete' in line]), 2)

    def test_log_names_the_preview_and_the_failed_file(self):
        preview = self.make_old_preview()
        with self.failing_delete({preview.house_image.name}):
            with self.assertLogs(self.LOGGER, level='WARNING') as logs:
                self.run_cleanup()
        message = '\n'.join(logs.output)
        self.assertIn(f'pk={preview.pk}', message)
        self.assertIn(preview.house_image.name, message)

    def test_other_previews_are_still_processed(self):
        first, second, third = (self.make_old_preview() for _ in range(3))
        with self.failing_delete({first.house_image.name}):
            with self.assertLogs(self.LOGGER, level='WARNING'):
                output = self.run_cleanup()
        self.assertEqual(list(DoorPreview.objects.values_list('pk', flat=True)), [first.pk])
        self.assertIn('Deleted 2 preview', output)
        self.assertIn('Kept 1 preview', output)

    def test_unexpected_error_on_one_preview_does_not_stop_the_run(self):
        first, _second = self.make_old_preview(), self.make_old_preview()
        real_delete = DoorPreview.delete

        def delete(instance, *args, **kwargs):
            if instance.pk == first.pk:
                raise RuntimeError('database hiccup')
            return real_delete(instance, *args, **kwargs)

        with patch.object(DoorPreview, 'delete', delete):
            with self.assertLogs(self.LOGGER, level='ERROR'):
                self.run_cleanup()
        self.assertEqual(list(DoorPreview.objects.values_list('pk', flat=True)), [first.pk])

    def test_a_later_run_retries_and_finishes_the_job(self):
        preview = self.make_old_preview()
        with self.failing_delete({preview.house_image.name}):
            with self.assertLogs(self.LOGGER, level='WARNING'):
                self.run_cleanup()
        self.assertEqual(DoorPreview.objects.count(), 1)
        output = self.run_cleanup()
        self.assertEqual(DoorPreview.objects.count(), 0)
        self.assertIn('Deleted 1 preview', output)

    def test_success_removes_both_files_and_the_record(self):
        preview = self.make_old_preview()
        paths = [preview.house_image.path, preview.preview_image.path]
        self.assertTrue(all(os.path.exists(p) for p in paths))
        output = self.run_cleanup()
        self.assertFalse(any(os.path.exists(p) for p in paths))
        self.assertEqual(DoorPreview.objects.count(), 0)
        self.assertIn('Deleted 1 preview', output)
        self.assertNotIn('Kept', output)
