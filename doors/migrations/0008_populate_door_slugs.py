from django.db import migrations
from django.utils.text import slugify


def fill_slugs(apps, schema_editor):
    Door = apps.get_model('doors', 'Door')
    for door in Door.objects.all():
        door.slug = slugify(door.name)[:200] or 'door'
        door.save(update_fields=['slug'])


class Migration(migrations.Migration):
    dependencies = [('doors', '0007_door_slug')]
    operations = [migrations.RunPython(fill_slugs, migrations.RunPython.noop)]
