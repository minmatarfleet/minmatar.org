"""DELETE /me/deletion - keep the account: cancel its scheduled deletion (#3225)."""

from authentication import AuthBearer
from users import deletion
from users.schemas import AccountDeletionSchema

PATH = "me/deletion"
METHOD = "delete"
ROUTE_SPEC = {
    "summary": "Keep your account: cancel its scheduled deletion",
    "auth": AuthBearer(),
    "response": {200: AccountDeletionSchema},
}


def delete_me_deletion(request):
    deletion.cancel(request.user)
    return deletion.payload(request.user)
