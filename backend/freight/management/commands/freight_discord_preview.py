"""
DM someone the freight group's Discord posts, built from live contracts.

Sends the new contract embed (for the newest outstanding contract, else
the newest contract) and the daily summary, exactly as the channel would
get them. Nothing is posted to the channel and no contract is marked
announced.

Usage (from backend/):

    pipenv run python manage.py freight_discord_preview 124039469488799746
    pipenv run python manage.py freight_discord_preview <id> --only daily
"""

from django.core.management.base import BaseCommand, CommandError

from discord.client import DiscordClient
from freight.helpers.discord_posts import (
    NO_MENTIONS,
    SILENT_FLAG,
    daily_summary_message,
    new_contract_payload,
)
from freight.models import FreightContract


def preview_contract():
    """The newest outstanding contract, else the newest of any status."""
    contracts = FreightContract.objects.order_by("-date_issued", "-pk")
    return contracts.filter(status="outstanding").first() or contracts.first()


class Command(BaseCommand):
    help = "DM a Discord user the freight new-contract and daily posts."

    def add_arguments(self, parser):
        parser.add_argument("discord_user_id", help="Discord user id")
        parser.add_argument(
            "--only", choices=("new", "daily"), help="Send just one post."
        )

    def handle(self, *args, **options):
        user_id = str(options["discord_user_id"])
        if not user_id.isdigit():
            raise CommandError("discord_user_id must be a Discord user id")
        only = options.get("only")
        client = DiscordClient()

        if only in (None, "new"):
            contract = preview_contract()
            if contract is None:
                self.stdout.write("No freight contracts: skipped the alert.")
            else:
                client.send_dm(user_id, payload=new_contract_payload(contract))
                self.stdout.write(
                    f"Sent the alert for contract {contract.contract_id}."
                )

        if only in (None, "daily"):
            client.send_dm(
                user_id,
                payload={
                    "content": daily_summary_message(),
                    "allowed_mentions": NO_MENTIONS,
                    "flags": SILENT_FLAG,
                },
            )
            self.stdout.write("Sent the daily summary.")
