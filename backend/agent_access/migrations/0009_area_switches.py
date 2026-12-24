from django.db import migrations, models

AREAS = [
    ("fleets", "Fleets"),
    ("ships", "Ships, doctrines and skills"),
    ("srp", "SRP"),
    ("tribes", "Tribes"),
    ("corporations", "Corporations"),
    ("freight", "Freight and buyback"),
    ("industry", "Industry"),
    ("market", "Market and LP"),
    ("structures", "Structures and intel"),
    ("campaigns", "Campaigns"),
    ("learning", "Learning"),
    ("tasks", "Tasks, help and your settings"),
    ("content", "Content and site settings"),
]


def add_switches(apps, schema_editor):
    """Every area starts switched off."""
    switch = apps.get_model("agent_access", "AgentAreaSwitch")
    for area, _label in AREAS:
        switch.objects.get_or_create(area=area)


class Migration(migrations.Migration):

    dependencies = [
        ("agent_access", "0008_redirect_allowlist"),
    ]

    operations = [
        migrations.CreateModel(
            name="AgentAreaSwitch",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "area",
                    models.CharField(
                        choices=AREAS, max_length=32, unique=True
                    ),
                ),
                (
                    "enabled",
                    models.BooleanField(
                        default=False,
                        help_text="Off: no pilot is offered this area's "
                        "tools.",
                    ),
                ),
            ],
            options={
                "verbose_name": "Agent area switch",
                "verbose_name_plural": "Agent area switches",
                "ordering": ["area"],
            },
        ),
        migrations.RunPython(add_switches, migrations.RunPython.noop),
    ]
