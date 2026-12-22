"""Which of a fleet's ships are for the viewer to bring."""

from typing import Literal

from applications.l3arn import is_academy
from capabilities.models import CharacterFittingReadiness

ViewerFit = Literal["open", "cant_fly_yet", "academy_only"]


def viewer_fits(user, composition) -> dict[str, ViewerFit]:
    """How each entry stands for the viewer, by key.

    Members leave the Academy's fits to its pilots. An Academy pilot leaves
    the ships none of their characters can fly yet; a ship nobody has been
    rated for stays open. The website's doctrine page says the same
    (viewer_fit in doctrine_groups.ts).
    """
    if not is_academy(user):
        for_all = {entry.key for entry in composition if not entry.is_academy}
        return {
            entry.key: "open" if entry.key in for_all else "academy_only"
            for entry in composition
        }
    academy = {entry.key for entry in composition if entry.is_academy}
    can_fly: dict[int, bool] = {}
    for (
        fitting_id,
        unlocked,
        ready,
    ) in CharacterFittingReadiness.objects.filter(
        character__user=user,
        fitting_id__in={e.fitting_id for e in composition if e.fitting_id},
    ).values_list(
        "fitting_id", "unlocked", "doctrine_ready"
    ):
        can_fly[fitting_id] = can_fly.get(fitting_id, False) or (
            unlocked or ready
        )
    return {
        entry.key: (
            "open"
            if entry.key in academy or can_fly.get(entry.fitting_id, True)
            else "cant_fly_yet"
        )
        for entry in composition
    }
