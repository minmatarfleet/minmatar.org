"""Take the intel task models out of Django's state. FCs ask Recon on the
fleet now (docs/fleets/scouting.md).

The tables stay until the next release: the containers of the last one keep
running for a while after this has run (docs/architecture/deploys.md)."""

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("intel", "0005_intel_tasks"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.DeleteModel(name="IntelTaskDelivery"),
                migrations.DeleteModel(name="IntelTaskPost"),
                migrations.DeleteModel(name="IntelTask"),
            ],
        ),
    ]
