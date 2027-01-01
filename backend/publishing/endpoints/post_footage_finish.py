"""POST "/footage/upload/{id}/finish" - check the parts, join the file."""

from app.errors import ErrorResponse
from publishing import footage
from publishing.endpoints.footage_auth import FootageUploadAuth
from publishing.endpoints.schemas import FootageFinishIn, FootageFinishOut

PATH = "/footage/upload/{int:footage_id}/finish"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: FootageFinishOut,
        400: ErrorResponse,
        404: ErrorResponse,
        502: ErrorResponse,
        503: ErrorResponse,
    },
    "auth": FootageUploadAuth(),
    "summary": "Finish a recording's upload once every part matches",
}


def post_footage_finish(request, footage_id: int, payload: FootageFinishIn):
    try:
        return 200, footage.finish(footage_id, request.auth, payload.md5s)
    except footage.FootageError as e:
        return e.status, ErrorResponse(detail=e.message)
