"""GET "/footage/upload" - the files an upload code is for."""

from publishing import footage
from publishing.endpoints.footage_auth import FootageUploadAuth
from publishing.endpoints.schemas import FootageUploadOut
from publishing.models import Footage

PATH = "/footage/upload"
METHOD = "get"
ROUTE_SPEC = {
    "response": {200: FootageUploadOut},
    "auth": FootageUploadAuth(),
    "summary": "The files of a footage upload, by its upload code",
}


def get_footage_upload(request):
    rows = Footage.objects.filter(batch=request.auth).order_by("id")
    return 200, {
        "part_bytes": footage.PART_BYTES,
        "files": [
            {
                "id": row.pk,
                "name": row.file_name,
                "size": row.size_bytes,
                "status": row.status,
            }
            for row in rows
        ],
    }
