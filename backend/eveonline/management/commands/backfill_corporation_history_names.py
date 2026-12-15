"""Queue the one-off backfill of corporation names for stored histories.

Histories synced from now on name their own corporations; this names the
corporations in histories synced before (outside and NPC corporations),
as untracked EveCorporation rows. It queues one run of
backfill_corporation_history_names, which stops at ESI downtime, a low error
budget or its batch limit without queueing itself again: run this again to
go on. --dry-run counts the ids and the calls without queueing anything.

Usage:
  python manage.py backfill_corporation_history_names --dry-run
  python manage.py backfill_corporation_history_names
"""

from django.core.management.base import BaseCommand

from eveonline.helpers.characters.corporation_history import (
    corporation_history_ids_without_a_name,
)
from eveonline.tasks.characters import (
    BACKFILL_NAMES_BATCH,
    BACKFILL_NAMES_MAX_BATCHES,
    backfill_corporation_history_names,
)


class Command(BaseCommand):
    help = "Queue one paced run naming the corporations in stored histories."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument(
            "--max-batches", type=int, default=BACKFILL_NAMES_MAX_BATCHES
        )

    def handle(self, *args, **options):
        if options["dry_run"]:
            count = len(
                corporation_history_ids_without_a_name(limit=10_000_000)
            )
            batches = -(-count // BACKFILL_NAMES_BATCH)
            self.stdout.write(
                f"{count} corporation id(s) without a name: {batches} "
                f"batch(es) of {BACKFILL_NAMES_BATCH}, one "
                "POST /universe/names/ call each when ESI knows every id."
            )
            return
        backfill_corporation_history_names.delay(
            max_batches=options["max_batches"]
        )
        self.stdout.write("Queued backfill_corporation_history_names.")
