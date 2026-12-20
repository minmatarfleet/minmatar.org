"""GET /manage/settings - the freight service settings."""

from authentication import AuthBearer
from app.errors import ErrorResponse
from freight.endpoints.manage.common import can_manage, forbidden
from freight.endpoints.manage.discount_common import user_names
from freight.endpoints.manage.settings_common import (
    FreightServiceSettings,
    settings_schema,
)
from freight.models import FreightSettings

PATH = "/manage/settings"
METHOD = "get"
ROUTE_SPEC = {
    "summary": "Freight service settings",
    "auth": AuthBearer(),
    "response": {200: FreightServiceSettings, 403: ErrorResponse},
}


def get_manage_settings(request):
    if not can_manage(request.user):
        return forbidden()
    settings = FreightSettings.load()
    names = user_names([settings.updated_by])
    return 200, settings_schema(settings, names, request.user)
