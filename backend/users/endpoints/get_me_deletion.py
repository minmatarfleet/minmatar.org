"""GET /me/deletion - the account's scheduled deletion and what it removes (#3225)."""

from authentication import AuthBearer
from users import deletion
from users.schemas import AccountDeletionSchema

PATH = "me/deletion"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Your account's scheduled deletion, and what deleting removes",
    "auth": AuthBearer(),
    "response": {200: AccountDeletionSchema},
}


def get_me_deletion(request):
    return deletion.payload(request.user)
