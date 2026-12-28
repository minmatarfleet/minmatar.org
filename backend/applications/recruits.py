"""How accepted pilots are getting on, for the Recruits tab
(docs/applications/recruits.md)."""

from applications.models import EveCorporationApplication


def accepted_into(corporation_id: int):
    return EveCorporationApplication.objects.filter(
        status="accepted", corporation_id=corporation_id
    )


def accepted_by(user):
    return EveCorporationApplication.objects.filter(
        status="accepted", processed_by=user
    )


def recruit_rows(applications) -> list[dict]:
    # The rows come in the next commit; this one fixes the response's shape.
    return list(applications.none())
