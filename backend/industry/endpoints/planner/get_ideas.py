"""GET /ideas - ships selling at our market that are worth building."""

from typing import List

from industry.endpoints.planner.schemas import BuildIdeaSchema
from industry.helpers.build_ideas import build_ideas

PATH = "ideas"
METHOD = "get"
ROUTE_SPEC = {
    "summary": (
        "Up to three ships that sell at our staging market and earn the most "
        "when built, from an hourly refresh"
    ),
    "response": {200: List[BuildIdeaSchema]},
}


def get_ideas(request):
    return build_ideas()
