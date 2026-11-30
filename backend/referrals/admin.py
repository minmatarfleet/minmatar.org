from app.admin_readonly import ReadOnlyAdmin
from django.contrib import admin

from .models import ReferralClick

admin.site.register(ReferralClick, ReadOnlyAdmin)
