"""Keep storage in sync with the database.

Django never deletes the file behind an ImageField. Without these handlers,
replacing a product photo, deleting a product, or deleting the AI-preview rows
that cascade from it leaves orphaned files (including customers' house photos)
in storage forever. Files are removed on transaction commit so a rolled-back
change never loses a file that is still referenced.
"""
import logging

from django.db import transaction
from django.db.models.signals import post_delete, pre_save
from django.dispatch import receiver

from .models import Door, DoorPreview

logger = logging.getLogger(__name__)

DOOR_IMAGE_FIELDS = ('image_main', 'image_2', 'image_3', 'image_4')
PREVIEW_IMAGE_FIELDS = ('house_image', 'preview_image')


def _delete_file(storage, name):
    try:
        storage.delete(name)
    except Exception:
        logger.exception('Could not delete stored file %s', name)


def _schedule_delete(field_file):
    if field_file and field_file.name:
        storage, name = field_file.storage, field_file.name
        transaction.on_commit(lambda: _delete_file(storage, name))


@receiver(post_delete, sender=Door)
def delete_door_files(sender, instance, **kwargs):
    seen = set()
    for field in DOOR_IMAGE_FIELDS:
        file = getattr(instance, field)
        if file and file.name and file.name not in seen:
            seen.add(file.name)
            _schedule_delete(file)


@receiver(post_delete, sender=DoorPreview)
def delete_preview_files(sender, instance, **kwargs):
    for field in PREVIEW_IMAGE_FIELDS:
        _schedule_delete(getattr(instance, field))


@receiver(pre_save, sender=Door)
def delete_replaced_door_files(sender, instance, **kwargs):
    """When a photo is replaced or cleared, remove the file it replaced."""
    if not instance.pk:
        return
    old = Door.objects.filter(pk=instance.pk).first()
    if old is None:
        return
    still_used = {getattr(instance, f).name for f in DOOR_IMAGE_FIELDS if getattr(instance, f)}
    for field in DOOR_IMAGE_FIELDS:
        old_file = getattr(old, field)
        if old_file and old_file.name and old_file.name not in still_used:
            _schedule_delete(old_file)
