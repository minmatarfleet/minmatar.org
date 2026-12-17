"""
Move tribe groups into another tribe, keeping every member, code and role.

A dry run unless ``--apply`` is given. Idempotent: run the same command
again to retry any pilot whose Discord role change failed.
See docs/tribes/moving-groups.md.

Prod (dry run, then the same with --apply)::

    docker compose -f docker-compose-prod.yml exec app \\
      python3 manage.py move_tribe_groups --to combat --create-name Combat \\
      --from capitals --from pulse --codes capitals.dreads ... \\
      --chief rat.sputin --channel-from capitals --archive-empty
"""

from django.core.management.base import BaseCommand, CommandError

from tribes.helpers.move_groups import MoveError, MovePlan, move_tribe_groups


class Command(BaseCommand):
    help = (
        "Move tribe groups (by code) into another tribe, creating it if "
        "asked, and swap each pilot's tribe Discord role. Dry run unless "
        "--apply."
    )

    def add_arguments(self, parser):
        parser.add_argument("--to", required=True, help="Target tribe slug.")
        parser.add_argument(
            "--codes",
            nargs="+",
            required=True,
            help="Group codes to move. Codes never change.",
        )
        parser.add_argument(
            "--from",
            dest="from_slugs",
            action="append",
            required=True,
            help="A tribe the groups come from (repeat). Its role is "
            "re-checked for every pilot in the moved groups.",
        )
        parser.add_argument(
            "--create-name",
            default="",
            help="Create the target tribe with this name if it is missing.",
        )
        parser.add_argument(
            "--chief",
            default="",
            help="Username to set as the target tribe's chief if it has none.",
        )
        parser.add_argument(
            "--channel-from",
            default="",
            help="A --from tribe whose announcement channel the target takes.",
        )
        parser.add_argument(
            "--overwrites-from",
            default="",
            help="A --from tribe whose Discord channel permissions the "
            "target's role gets, before anyone's role changes.",
        )
        parser.add_argument(
            "--restore-target",
            action="store_true",
            help="Restore the target tribe if it is archived (to move back).",
        )
        parser.add_argument(
            "--archive-empty",
            action="store_true",
            help="Archive a --from tribe left with no groups.",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Write the changes. Without it nothing is written.",
        )

    def _line(self, message: str) -> None:
        self.stdout.write(message)
        self.stdout.flush()

    def handle(self, *args, **options):
        plan = MovePlan(
            to_slug=options["to"],
            codes=options["codes"],
            from_slugs=options["from_slugs"],
            create_name=options["create_name"],
            chief_username=options["chief"],
            channel_from=options["channel_from"],
            archive_empty=options["archive_empty"],
            overwrites_from=options["overwrites_from"],
            restore_target=options["restore_target"],
        )
        apply = options["apply"]
        if not apply:
            self.stdout.write("DRY RUN: nothing is written.")
        try:
            # Lines print as they happen; Discord role calls are paced by
            # DiscordClient (5 a second, backing off on 429s).
            report = move_tribe_groups(plan, apply=apply, echo=self._line)
        except MoveError as error:
            raise CommandError(str(error)) from error
        if report.failures:
            self.stdout.write(
                self.style.WARNING(
                    f"{len(report.failures)} role change(s) failed. Run the "
                    "same command again to retry them."
                )
            )
        elif apply:
            self.stdout.write(self.style.SUCCESS("Move complete."))
        else:
            self.stdout.write(
                self.style.SUCCESS("Dry run done. Add --apply to run it.")
            )
