"""The corporation affiliations payload shared by GET, PUT and DELETE
corporations/{corporation_id}/affiliations (#3004)."""

from eveonline.models import EveCorporation
from groups.helpers import corporation_affiliations as helpers


def load_corporation(corporation_id: int):
    return (
        EveCorporation.objects.filter(corporation_id=corporation_id)
        .select_related("alliance", "faction")
        .first()
    )


def affiliations_payload(corporation: EveCorporation) -> dict:
    rows = helpers.affiliation_rows(corporation)
    effective = helpers.effective_affiliation(rows)
    entries, primaries = helpers.history(corporation=corporation)
    return {
        "corporation_id": corporation.corporation_id,
        "name": corporation.name,
        "ticker": corporation.ticker,
        "type": corporation.type,
        "effective_affiliation": str(effective) if effective else None,
        "affiliations": [
            {
                "affiliation_id": row.affiliation.pk,
                "name": str(row.affiliation),
                "description": row.affiliation.description,
                "priority": row.affiliation.priority,
                "listed": row.listed,
                "via": row.via,
            }
            for row in rows
        ],
        "generate_corporation_groups": corporation.generate_corporation_groups,
        "corporation_groups": [
            {"name": g.group.name, "group_type": g.group_type}
            for g in helpers.corporation_groups(corporation)
        ],
        "history": [
            {
                "affiliation_name": e.affiliation_name,
                "action": e.action,
                "changed_by": (
                    primaries[e.changed_by_id].character_name
                    if e.changed_by_id in primaries
                    else (e.changed_by.username if e.changed_by else None)
                ),
                "changed_at": e.changed_at,
            }
            for e in entries
        ],
    }
