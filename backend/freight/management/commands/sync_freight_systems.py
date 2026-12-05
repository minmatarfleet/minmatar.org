"""Fill freight bank details, hub gate exits and NPC stations from ESI."""

from django.core.management.base import BaseCommand

from freight.helpers.system_bank import sync_freight_systems


class Command(BaseCommand):
    help = (
        "Fill missing coordinates, security and regions for the freight "
        "system bank, work out each hub's gate exit, load NPC stations "
        "and resolve blocked station type ids."
    )

    def handle(self, *args, **options):
        counts = sync_freight_systems()
        self.stdout.write(
            "Synced freight systems: "
            + ", ".join(f"{key} {value}" for key, value in counts.items())
        )
