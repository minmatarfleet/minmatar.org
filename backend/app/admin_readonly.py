"""View-only admin for records nobody should hand-edit (#3014).

Audit and history logs, ledgers, rollups rebuilt by Celery, ESI mirrors and
raw market data. A wrong value is fixed by re-syncing it from its source,
not by editing the row; the admin keeps them for looking things up.
"""

from django.contrib import admin


class ReadOnlyAdminMixin:
    """No add, change or delete: list and detail pages are view-only."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ReadOnlyAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    """For models registered without their own admin class."""
