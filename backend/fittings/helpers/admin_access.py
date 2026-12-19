"""Who may administer fittings and doctrines on the site (RDY-01..06)."""

from groups.helpers.feature_access import can_use_feature


def can_admin_fittings(user) -> bool:
    """Superusers and pilots with the ``fittings.admin`` feature.

    ``can_use_feature`` already lets an active superuser through and
    refuses anonymous and inactive accounts.
    """
    return can_use_feature(user, "fittings.admin")
