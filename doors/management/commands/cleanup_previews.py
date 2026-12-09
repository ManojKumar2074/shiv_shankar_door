"""
Delete old AI-preview records and their image files.

Every AI preview stores the visitor's photo and the generated result. Nothing
removes them, so storage and the database grow forever. Run this periodically:

    python manage.py cleanup_previews --dry-run     # show what would be deleted
    python manage.py cleanup_previews               # delete previews older than 7 days
    python manage.py cleanup_previews --days 30

A preview's database record is deleted ONLY when both of its image files were
deleted (or were already gone). If a file cannot be deleted, the record is kept
so the next run can retry, and the failure is logged with the preview id and
the file reference.
"""
import logging
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from doors.models import DoorPreview

logger = logging.getLogger(__name__)

IMAGE_FIELDS = ('house_image', 'preview_image')


class Command(BaseCommand):
    help = 'Delete AI-preview records (and their image files) older than N days.'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=7,
                            help='Delete previews older than this many days (default 7).')
        parser.add_argument('--dry-run', action='store_true',
                            help='Only report what would be deleted.')

    def handle(self, *args, **options):
        days = options['days']
        if days < 1:
            raise CommandError('--days must be at least 1.')

        cutoff = timezone.now() - timedelta(days=days)
        old_previews = DoorPreview.objects.filter(created_at__lt=cutoff)

        if options['dry_run']:
            total = old_previews.count()
            self.stdout.write(f'Dry run: {total} preview(s) older than {days} day(s) would be deleted.')
            return

        # Collect ids first, then load one record at a time. This avoids holding
        # a database cursor open while rows are being deleted.
        preview_ids = list(old_previews.values_list('pk', flat=True))

        deleted = 0
        kept = 0
        for preview_id in preview_ids:
            try:
                if self._delete_preview(preview_id):
                    deleted += 1
                else:
                    kept += 1
            except Exception:
                # One bad preview must never stop the rest of the run
                kept += 1
                logger.error('Unexpected error while cleaning up preview pk=%s; '
                             'record kept for the next run', preview_id, exc_info=True)

        self.stdout.write(self.style.SUCCESS(
            f'Deleted {deleted} preview(s) older than {days} day(s).'))
        if kept:
            self.stdout.write(self.style.WARNING(
                f'Kept {kept} preview(s) because a file or record could not be deleted; '
                f'they will be retried on the next run. See the log for details.'))

        from core.ratelimit import purge_old
        self.stdout.write(f'Purged {purge_old()} expired rate-limit record(s).')

    def _delete_preview(self, preview_id):
        """
        Delete one preview's files and then its record.

        Returns True if the record was deleted, False if it was kept because at
        least one file could not be deleted.
        """
        preview = DoorPreview.objects.filter(pk=preview_id).first()
        if preview is None:                      # already removed by someone else
            return True

        failed_files = []
        # Try BOTH files even if the first one fails, through the storage
        # backend (local disk or Cloudinary).
        for field_name in IMAGE_FIELDS:
            field = getattr(preview, field_name)
            if not field:
                continue
            file_name = field.name
            try:
                field.delete(save=False)
            except Exception:
                failed_files.append(file_name)
                logger.warning(
                    'Could not delete %s (%s) for preview pk=%s; '
                    'keeping the record so cleanup can retry',
                    field_name, file_name, preview.pk, exc_info=True)

        if failed_files:
            return False

        preview.delete()
        return True
