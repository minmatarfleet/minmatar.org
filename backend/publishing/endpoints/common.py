"""Shared checks for /api/publishing endpoints (not a route module)."""

from __future__ import annotations

from groups.helpers.feature_access import require_feature

SUBMIT = "publishing.submit"
APPROVE = "publishing.approve"
SETUP = "publishing.setup"


def denied_submit(user):
    return require_feature(user, SUBMIT)


def denied_approve(user):
    return require_feature(user, APPROVE)


def denied_setup(user):
    return require_feature(user, SETUP)
