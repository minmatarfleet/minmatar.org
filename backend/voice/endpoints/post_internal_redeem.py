"""POST /api/voice/internal/redeem: spend a connect token."""

from voice import join_events
from voice.connect import redeem
from voice.endpoints.base import router
from voice.endpoints.internal_auth import InternalSecret, record_for
from voice.endpoints.schemas import VoiceInternalRedeemRequest


@router.post(
    "/internal/redeem",
    auth=InternalSecret(),
    include_in_schema=False,
    response={200: dict, 404: dict},
)
def post_internal_redeem(request, payload: VoiceInternalRedeemRequest):
    """Spend a connect token (the Mumble password) and bind the certificate.

    Every outcome is recorded (``voice_connected`` or
    ``voice_connect_failed``), so joins can be matched against Connect
    presses on /voice. The token itself is never recorded.
    """
    result = redeem(payload.password, payload.cert_hash)
    status, body = record_for(result.identity)
    join_events.record(result, body if status == 200 else None)
    return status, body
