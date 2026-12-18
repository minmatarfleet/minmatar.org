"""GET "/mine/count" - the Neocom count."""

from authentication import AuthBearer
from taskboard.queries import task_count
from taskboard.schemas import TaskCountResponse

PATH = "/mine/count"
METHOD = "get"
ROUTE_SPEC = {
    "tags": ["Tasks"],
    "response": {200: TaskCountResponse},
    "auth": AuthBearer(),
    "summary": "How many open tasks the signed-in pilot has, and how many need them",
}


def get_my_task_count(request):
    return 200, task_count(request.user)
