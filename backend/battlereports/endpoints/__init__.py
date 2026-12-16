"""Compose the /api/brs routes. Import order is route order: ``/preview``
before ``/{slug}``."""

# pylint: disable=unused-import
from battlereports.endpoints.base import router
from battlereports.endpoints import get_reports  # noqa: F401
from battlereports.endpoints import post_report  # noqa: F401
from battlereports.endpoints import get_preview  # noqa: F401
from battlereports.endpoints import get_report  # noqa: F401
from battlereports.endpoints import patch_report  # noqa: F401
from battlereports.endpoints import delete_report  # noqa: F401
from battlereports.endpoints import post_rebuild  # noqa: F401

__all__ = ["router"]
