"""The upload code of a batch of footage (not a route module)."""

from ninja.security import HttpBearer

from publishing import footage


class FootageUploadAuth(HttpBearer):
    """``Authorization: Bearer <upload code>``: sets request.auth to the
    batch. It opens only that batch's files, for a week at most."""

    def authenticate(self, request, token):
        return footage.batch_of(token)
