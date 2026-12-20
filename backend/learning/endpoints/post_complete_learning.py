"""POST /learnings/{slug}/complete — mark a learning complete and recompute awards."""

from app.errors import ErrorResponse
from authentication import AuthBearer
from learning.helpers import mark_learning_complete
from learning.models import ContentKind, Learning
from learning.schemas import CompleteLearningResponse
from learning.serialization import serialize_award

PATH = "learnings/{slug}/complete"
METHOD = "post"
ROUTE_SPEC = {
    "summary": "Mark a learning as complete for the authenticated user.",
    "auth": AuthBearer(),
    "response": {
        200: CompleteLearningResponse,
        403: ErrorResponse,
        404: ErrorResponse,
    },
}


def post_complete_learning(request, slug: str):
    learning = Learning.objects.filter(slug=slug, published=True).first()
    if learning is None:
        return 404, ErrorResponse(detail="Learning not found.")

    if learning.content_kind == ContentKind.MENTOR_CLASS:
        # A class is completed by its mentor, never by the pilot.
        return 403, ErrorResponse(
            detail="A class with a mentor is marked complete by the mentor."
        )

    _, _, awarded = mark_learning_complete(request.user, learning)
    return CompleteLearningResponse(
        learning_slug=learning.slug,
        completed=True,
        newly_awarded=[serialize_award(a) for a in awarded],
    )
