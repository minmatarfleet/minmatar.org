"""Who a group flies with: the other groups of its bloc, and why."""

from __future__ import annotations

from intel.affiliations import resolve
from intel.models import IntelAffiliation, IntelBloc, IntelEntity

MAIN = "main"
Status = IntelAffiliation.Status


def _row(
    entity: IntelEntity,
    relation: str,
    why: IntelAffiliation | None,
    with_why: bool,
):
    likely = bool(why and why.status == Status.SUGGESTED)
    if not with_why:
        why = None
    evidence = (why.evidence or {}) if why else {}
    return {
        "kind": entity.kind,
        "id": entity.eve_id,
        "name": entity.name or f"{entity.get_kind_display()} {entity.eve_id}",
        "relation": relation,
        "likely": likely,
        "affiliation_id": why.id if why else None,
        "share": evidence.get("share"),
        "since": why.first_month if why else None,
    }


def flies_with(entity: IntelEntity, *, with_why: bool) -> list[dict]:
    """The main alliance first, then the surest others.

    ``with_why`` adds the evidence, which is for those who decide on it.

    ``affiliation_id`` is the row a decision is made on: for the main it is
    this group's own affiliation, and a group that is itself flying under a
    main can't decide about its siblings from here.
    """
    if not entity.pk:
        return []
    entry = resolve.bloc_for_group(entity.kind, entity.eve_id)
    if entry is None:
        return []
    bloc = (
        IntelBloc.objects.select_related("anchor")
        .filter(pk=entry["id"])
        .first()
    )
    if bloc is None:
        return []
    rows = list(
        IntelAffiliation.objects.filter(
            bloc=bloc,
            ended=False,
            status__in=[Status.CONFIRMED, Status.SUGGESTED],
        )
        .exclude(entity__kind=IntelEntity.Kind.CHARACTER)
        .select_related("entity")
        .order_by("-status", "-confidence", "entity__name")
    )
    rows.sort(key=lambda r: r.status != Status.CONFIRMED)
    own = next((r for r in rows if r.entity_id == entity.pk), None)
    is_main = bloc.anchor_id == entity.pk
    found = []
    if bloc.anchor and not is_main:
        found.append(_row(bloc.anchor, MAIN, own, with_why))
    for row in rows:
        if row.entity_id in (entity.pk, bloc.anchor_id):
            continue
        out = _row(row.entity, row.relation, row, with_why)
        if not is_main:
            out["affiliation_id"] = None
        found.append(out)
    return found


def confirmed_main(entity: IntelEntity) -> IntelAffiliation | None:
    """The confirmed affiliation that puts this group under a main."""
    if not entity.pk:
        return None
    return (
        IntelAffiliation.objects.filter(
            entity=entity, status=Status.CONFIRMED, ended=False
        )
        .exclude(bloc__anchor=None)
        .exclude(bloc__anchor=entity)
        .select_related("bloc__anchor")
        .first()
    )
