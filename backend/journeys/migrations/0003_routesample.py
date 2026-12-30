from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("journeys", "0002_journey_corridor"),
    ]

    operations = [
        migrations.CreateModel(
            name="RouteSample",
            fields=[
                ("key", models.CharField(max_length=64, primary_key=True, serialize=False)),
                ("data", models.JSONField()),
                ("expires_at", models.DateTimeField(db_index=True)),
            ],
        ),
    ]
