from django.db import models
from django.contrib.auth.models import User

# The unique key covers page and identifier, which MySQL caps at 3072 bytes.
PAGE_MAX_LENGTH = 255


class ReferralClick(models.Model):
    # The page's address, or its short name for the site's own pages.
    page = models.CharField(max_length=PAGE_MAX_LENGTH)
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    identifier = models.CharField(max_length=80)

    class Meta:
        unique_together = (("page", "user", "identifier"),)
