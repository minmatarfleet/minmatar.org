"""POST "/footage/upload/{id}/links" - links for a file's missing parts."""

from app.errors import ErrorResponse
from publishing import footage
from publishing.endpoints.footage_auth import FootageUploadAuth
from publishing.endpoints.schemas import FootageLinksIn, FootageLinksOut

PATH = "/footage/upload/{int:footage_id}/links"
METHOD = "post"
ROUTE_SPEC = {
    "response": {
        200: FootageLinksOut,
        404: ErrorResponse,
        502: ErrorResponse,
        503: ErrorResponse,
    },
    "auth": FootageUploadAuth(),
    "summary": "Signed links for the parts of a recording not yet stored",
}


def post_footage_links(request, footage_id: int, payload: FootageLinksIn):
    try:
        return 200, footage.links(footage_id, request.auth, payload.redo)
    except footage.FootageError as e:
        return e.status, ErrorResponse(detail=e.message)
