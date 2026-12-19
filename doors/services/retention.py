"""Automatic deletion of customers' AI-preview photos after a retention period."""
import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from doors.models import DoorPreview

logger = logging.getLogger(__name__)


def purge_expired_previews(days=None, limit=25):
    """Delete up to ``limit`` previews older than ``days`` (files go with them).

    Called opportunistically after a preview is created, so the retention promise
    shown on the AI page holds even if no scheduled job is configured. The
    ``cleanup_previews`` command remains the bulk/cron option.
    """
    days = settings.PREVIEW_RETENTION_DAYS if days is None else days
    cutoff = timezone.now() - timedelta(days=days)
    expired = list(DoorPreview.objects.filter(created_at__lt=cutoff).order_by('created_at')[:limit])
    deleted = 0
    for preview in expired:
        try:
            preview.delete()          # doors.signals removes the stored files on commit
            deleted += 1
        except Exception:
            logger.exception('Could not purge expired preview pk=%s', preview.pk)
    return deleted
