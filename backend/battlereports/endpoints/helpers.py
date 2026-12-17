from battlereports.models import BattleReport
from battlereports.services import access


def visible(request, slug: str):
    """(report, None), or (None, (status, body)) when it can't be opened.

    A members-only report answers 403 for a signed-out visitor, so the page
    can ask them to log in, and 404 for a signed-in non-member, so the
    report's existence doesn't leak.
    """
    report = (
        BattleReport.objects.select_related("created_by")
        .filter(slug=slug)
        .first()
    )
    if report is None:
        return None, (404, {"detail": "No battle report here."})
    if not access.may_view(request.user, report):
        if not access.signed_in(request.user):
            return None, (
                403,
                {"detail": "This battle report is for alliance members."},
            )
        return None, (404, {"detail": "No battle report here."})
    return report, None


def managed(request, slug: str):
    report, error = visible(request, slug)
    if error:
        return None, error
    if not access.may_manage(request.user, report):
        return None, (
            403,
            {"detail": "Only the report's creator can change it."},
        )
    return report, None
