"""POST /connect-codes - a one-time code that starts a connect flow."""

from ninja import Router, Schema
from pydantic import Field

from app.errors import ErrorResponse
from authentication import AuthBearer
from users import connect_codes

router = Router(tags=["Authentication"])


class ConnectCodeRequest(Schema):
    # The value of the connect_nonce cookie the website set on the browser.
    nonce: str = Field(min_length=32, max_length=128)


class ConnectCodeResponse(Schema):
    code: str
    expires_in: int


@router.post(
    "/connect-codes",
    auth=AuthBearer(),
    response={200: ConnectCodeResponse, 503: ErrorResponse},
    summary="Mint a one-time code that starts a connect flow",
    description=(
        "For the website's server: the browser then opens a connect URL "
        "with ?code=, carrying the connect_nonce cookie it was minted with. "
        "The code works once, for two minutes."
    ),
)
def post_connect_code(request, payload: ConnectCodeRequest):
    try:
        code = connect_codes.issue(request.user, payload.nonce)
    except connect_codes.CodeUnavailable:
        return 503, ErrorResponse(detail="Try again in a minute")
    return {"code": code, "expires_in": connect_codes.CODE_SECONDS}
