from django.db import migrations, models


def normalize_room_statuses(apps, schema_editor):
    Rooms = apps.get_model('Properties', 'Rooms')
    database = schema_editor.connection.alias
    status_map = {
        'true': 'Available',
        '1': 'Available',
        'available': 'Available',
        'false': 'Unavailable',
        '0': 'Unavailable',
        'unavailable': 'Unavailable',
        'occupied': 'Occupied',
    }

    for room in Rooms.objects.using(database).only('pk', 'status').iterator():
        normalized_status = status_map.get(
            str(room.status).casefold(),
            'Available',
        )
        if room.status != normalized_status:
            Rooms.objects.using(database).filter(pk=room.pk).update(
                status=normalized_status,
            )


class Migration(migrations.Migration):

    dependencies = [
        ('Properties', '0005_alter_rooms_adults'),
    ]

    operations = [
        migrations.RunPython(
            normalize_room_statuses,
            migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name='rooms',
            name='status',
            field=models.CharField(
                choices=[
                    ('Available', 'Available'),
                    ('Occupied', 'Occupied'),
                    ('Unavailable', 'Unavailable'),
                ],
                default='Available',
                max_length=20,
            ),
        ),
    ]
