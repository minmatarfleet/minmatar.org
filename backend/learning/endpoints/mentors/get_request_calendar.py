"""GET "/requests/{request_id}/calendar" - a booked class as an .ics file.

No login: the key in the link (learning.mentors.calendar) is the access
check, so the link works from a Discord DM in any browser. The website's
/api/mentors/calendar.ics passes it through.
"""

from django.http import HttpResponse

from learning.endpoints.mentors.common import get_request, handles_errors
from learning.mentors import calendar, service
from learning.mentors.service import MentorError

PATH = "/requests/{request_id}/calendar"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "A booked mentor class as an iCalendar (.ics) file.",
    "auth": None,
    "response": {404: dict},
}


@handles_errors
def get_request_calendar(request, request_id: int, key: str = ""):
    if not calendar.key_matches(request_id, key):
        raise MentorError("Class not found.", 404)
    req = get_request(request_id)
    if req.starts_at is None:
        raise MentorError("This class has no time yet.", 404)
    names = service.pilot_identity([req.pilot_id, req.mentor.user_id])
    text = calendar.ics_text(
        req,
        mentor_name=names.get(req.mentor.user_id, {}).get("name", "Mentor"),
        pilot_name=names.get(req.pilot_id, {}).get("name", "Pilot"),
    )
    response = HttpResponse(text, content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="mentor-class-{req.pk}.ics"'
    )
    response["Cache-Control"] = "no-store"
    return response
