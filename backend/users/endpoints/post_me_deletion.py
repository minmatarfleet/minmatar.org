"""POST /me/deletion - schedule the account's deletion (#3225).

The account is deleted after the recovery window; asking again keeps the
first date.
"""

from authentication import AuthBearer
from users import deletion
from users.schemas import AccountDeletionSchema

PATH = "me/deletion"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Delete your account after the recovery window",
    "auth": AuthBearer(),
    "response": {200: AccountDeletionSchema},
}


def post_me_deletion(request):
    deletion.schedule(request.user)
    return deletion.payload(request.user)
